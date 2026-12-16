import java.nio.file.*;
import java.io.*;
import org.example.service.AccountService;
import org.example.service.AccessService;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.h2.tools.RunScript;

class VerifyDatabase {
    public static void main(String[] args) throws Exception {
        String sql = Files.readString(Path.of(args[0]));
        // Only the portable schema and seed statements run on the isolated H2 database.
        String schema = sql.substring(sql.indexOf("CREATE TABLE "),sql.indexOf("SELECT COUNT(*) AS base_tables"));
        var source = new DriverManagerDataSource("jdbc:h2:mem:install;MODE=MySQL;DB_CLOSE_DELAY=-1","sa","");
        try (var conn=source.getConnection()) {
            RunScript.execute(conn,new StringReader(schema.replace("START TRANSACTION;", "SET AUTOCOMMIT FALSE;")));
        }
        var db=new JdbcTemplate(source);
        assert db.queryForObject("SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA='PUBLIC' AND TABLE_TYPE='BASE TABLE'",Integer.class)==36;
        assert db.queryForObject("SELECT COUNT(*) FROM sys_tenant_menu",Integer.class)==34;
        assert db.queryForObject("SELECT COUNT(*) FROM wms_inventory",Integer.class)==0;
        var accounts=new AccountService(db,new AccessService(db));
        var login=accounts.login("default","admin",new BufferedReader(new InputStreamReader(System.in)).readLine());
        var profile=accounts.resolve(login.token());
        assert profile.warehouse().equals("WH001") && profile.role().equals("platform");
        assert profile.menus().size()==31;
        assert profile.permissions().contains("platform:menus") && profile.permissions().contains("admin:knowledge");
        assert !profile.permissions().contains("freeze:approve") && !profile.permissions().contains("freeze:request");
        accounts.logout(login.token());
        assert db.queryForObject("SELECT COUNT(*) FROM sys_session",Integer.class)==0;
        assert db.queryForObject("SELECT COUNT(*) FROM sys_event",Integer.class)==2;
        System.out.println("36 tables, 34 tenant grants, 31 admin menus, login, session, logout and audit OK");
    }
}
