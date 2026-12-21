-- 仅在 WMS 业务库执行。由授权上游登记，聊天与 Java 登录角色只读。
BEGIN;
CREATE TABLE public.wms_handover (
    tenant varchar(64), warehouse varchar(64), kind varchar(16) CHECK(kind IN ('inbound','outbound')),
    order_no varchar(64), material varchar(64), record_no varchar(64) CHECK (btrim(record_no)<>''),
    transferred_at timestamptz NOT NULL,
    deliverer_ref varchar(128) CHECK (btrim(deliverer_ref)<>''),
    receiver_ref varchar(128) CHECK (btrim(receiver_ref)<>''),
    proof_ref varchar(128) CHECK (btrim(proof_ref)<>''),
    PRIMARY KEY(tenant,warehouse,kind,order_no,material,record_no),
    FOREIGN KEY(tenant,warehouse,kind,order_no,material)
        REFERENCES public.wms_activity(tenant,warehouse,kind,order_no,material)
);
CREATE INDEX handover_order ON public.wms_handover(tenant,warehouse,order_no,transferred_at DESC);
GRANT SELECT ON public.wms_handover TO wms_java;
COMMIT;
