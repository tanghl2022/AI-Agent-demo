BEGIN;
CREATE TABLE wms_cell (
 tenant varchar(64),warehouse varchar(64),cell varchar(128),area varchar(64) NOT NULL,
 shelf varchar(64) NOT NULL,row_no int NOT NULL CHECK(row_no>0),col_no int NOT NULL CHECK(col_no>0),
 level_no int NOT NULL CHECK(level_no>0),
 PRIMARY KEY(tenant,warehouse,cell), UNIQUE(tenant,warehouse,area,shelf,row_no,col_no,level_no),
 FOREIGN KEY(tenant,warehouse) REFERENCES sys_warehouse(tenant,id)
);
CREATE TABLE wms_box (
 tenant varchar(64),warehouse varchar(64),box varchar(64),cell varchar(128) NOT NULL,
 PRIMARY KEY(tenant,warehouse,box), FOREIGN KEY(tenant,warehouse,cell) REFERENCES wms_cell
);
CREATE TABLE wms_box_slot (
 tenant varchar(64),warehouse varchar(64),box varchar(64),slot int CHECK(slot>0),
 material varchar(128) NOT NULL,lot varchar(128) NOT NULL,qty int NOT NULL CHECK(qty>0),
 PRIMARY KEY(tenant,warehouse,box,slot), FOREIGN KEY(tenant,warehouse,box) REFERENCES wms_box,
 FOREIGN KEY(tenant,warehouse,material) REFERENCES wms_inventory(tenant,warehouse,material_code)
);
CREATE INDEX wms_slot_material ON wms_box_slot(tenant,warehouse,material);
GRANT SELECT ON wms_cell,wms_box,wms_box_slot TO wms_java;
INSERT INTO wms_cell SELECT tenant,warehouse,location_code,'A','S01',1,right(location_code,3)::int,1
 FROM wms_inventory_location WHERE tenant='sim37';
INSERT INTO wms_box SELECT tenant,warehouse,'BOX-'||cell,cell FROM wms_cell WHERE tenant='sim37';
INSERT INTO wms_box_slot SELECT tenant,warehouse,'BOX-'||location_code,n,material_code,'B-'||material_code,
 CASE WHEN n=1 THEN quantity/2 ELSE quantity-quantity/2 END
 FROM wms_inventory_location CROSS JOIN generate_series(1,2) n WHERE tenant='sim37';
COMMIT;
