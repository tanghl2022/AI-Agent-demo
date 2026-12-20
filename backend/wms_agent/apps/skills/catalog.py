"""从受信部署目录构建只读快照。只解析扁平 YAML 标量，不构造 YAML 对象。"""
from dataclasses import dataclass
from pathlib import Path
from typing import AbstractSet, Iterable

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Skill(BaseModel):
    """目录名对应唯一方法名。action 只用于匹配已授权的候选。"""
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    name: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    description: str = Field(min_length=1)
    version: int = Field(gt=0)
    action: str = Field(min_length=1)
    body: str = Field(min_length=1)
    also_for: tuple[str, ...] = ()

    @field_validator("also_for", mode="before")
    @classmethod
    def parse_actions(cls, value):
        """兼容原扁平 YAML，每项动作仍由应用目录负责校验。"""
        return tuple(key.strip() for key in value.split(",")) if isinstance(value, str) else value

    def instructions(self, query):
        """必读正文始终保留。参考段按标题关键词匹配，禁止解析路径或执行指令。"""
        import re
        sections = re.split(r"(?m)^### 按需[：:]([^\n]+)\n", self.body)
        main = sections[0].strip()
        if not main:
            return ""
        selected = [main]
        for title, detail in zip(sections[1::2], sections[2::2]):
            if any(term in query for term in title.split()):
                selected.append(detail.strip())
        return "\n".join(selected)

    @property
    def actions(self):
        return (self.action, *self.also_for)

    @model_validator(mode="after")
    def distinct(self):
        if not all(self.actions) or len(set(self.actions)) != len(self.actions):
            raise ValueError("动作不能为空或重复")
        return self



@dataclass(frozen=True)
class Catalog:
    """按调用方给出的动作顺序和目录名确定组合顺序，不传入外部描述。"""
    entries: tuple[Skill, ...]

    def methods(self, actions: Iterable[str]) -> tuple[str, ...]:
        bodies = []
        for action in dict.fromkeys(actions):
            matched = [item.body for item in self.entries if action in item.actions]
            if not matched:
                return ()
            bodies.extend(body for body in matched if body not in bodies)
        return tuple(bodies)


def _parse(text: str) -> Skill:
    header, separator, body = text.removeprefix("---\n").partition("\n---\n")
    if not text.startswith("---\n") or not separator:
        raise ValueError("缺少 YAML 头")
    node = yaml.compose(header, Loader=yaml.SafeLoader)
    if not isinstance(node, yaml.MappingNode):
        raise ValueError("需要键值元数据")
    fields = {}
    for key, value in node.value:
        if not isinstance(key, yaml.ScalarNode) or not isinstance(value, yaml.ScalarNode):
            raise ValueError("只允许标量字段")
        if key.tag != "tag:yaml.org,2002:str" or value.tag not in {
                "tag:yaml.org,2002:str", "tag:yaml.org,2002:int"}:
            raise ValueError("字段必须为文本或整数")
        if key.value in fields or key.value == "body":
            raise ValueError("重复字段或正文冲突")
        fields[key.value] = value.value
    return Skill(body=body, **fields)


def discover(root: Path, allowed: AbstractSet[str]) -> Catalog:
    """仅扫描指定根的一层子目录。遇到无效定义拒绝发布不完整快照。"""
    if root.is_symlink() or root.resolve(strict=True) != root.absolute():
        raise ValueError("方法根必须为本地实体目录")
    root = root.absolute()
    entries = []
    for folder in sorted(root.iterdir(), key=lambda item: item.name):
        if folder.is_symlink():
            raise ValueError("方法目录不能使用链接")
        if not folder.is_dir():
            continue
        path = folder / "SKILL.md"
        if path.is_symlink() or path.resolve() != path:
            raise ValueError(f"不允许链接方法目录或文件 {folder.name}")
        if not path.is_file():
            raise ValueError(f"方法目录缺少 SKILL.md {folder.name}")
        try:
            item = _parse(path.read_text(encoding="utf-8-sig"))
        except (ValueError, yaml.YAMLError) as exc:
            raise ValueError(f"无效业务方法 {folder.name}") from exc
        if item.name != folder.name or not set(item.actions) <= allowed:
            raise ValueError(f"目录与名称不一致或动作未注册 {folder.name}")
        entries.append(item)
    return Catalog(tuple(entries))
