"""可信请求上下文；凭证只存在于当前调用，不进入状态或检查点。"""
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic.alias_generators import to_camel


class RequestContext(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True,
                              str_strip_whitespace=True, extra="forbid", frozen=True)

    request_id: str = Field(min_length=1)
    conversation_id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    warehouse_id: str | None = Field(default=None, min_length=1)
    authorization: SecretStr | None = Field(default=None, exclude=True, repr=False)
