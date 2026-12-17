-- Optional local exercise grant. Applies to all sim37 platform members.
DO $grant$
BEGIN
    IF current_database() <> 'std_wms_ai' THEN
        RAISE EXCEPTION 'Expected std_wms_ai';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM sys_user_role a
        JOIN sys_tenant t ON t.id = a.tenant AND t.enabled
        JOIN sys_warehouse w ON w.tenant = a.tenant AND w.id = a.warehouse AND w.enabled
        JOIN sys_user u ON u.tenant = a.tenant AND u.id = a.user_id AND u.enabled
        JOIN sys_role r ON r.tenant = a.tenant AND r.id = a.role_id AND r.enabled
        JOIN sys_tenant_menu tm ON tm.tenant = a.tenant AND tm.menu_code = 'monitor'
        JOIN sys_menu m ON m.code = tm.menu_code AND m.enabled AND m.permission_code = 'monitor:read'
        WHERE a.tenant = 'sim37' AND a.warehouse = 'WH001'
          AND a.user_id = 'admin' AND a.role_id = 'platform'
    ) THEN
        RAISE EXCEPTION 'Check active sim37/WH001 admin platform membership and tenant monitor menu';
    END IF;

    INSERT INTO sys_role_menu (tenant, role_id, menu_code)
    VALUES ('sim37', 'platform', 'monitor')
    ON CONFLICT (tenant, role_id, menu_code) DO NOTHING;
    IF FOUND THEN
        RAISE NOTICE 'Granted sim37/platform monitor:read';
    ELSE
        RAISE NOTICE 'Already granted sim37/platform monitor:read';
    END IF;
END
$grant$;
