-- A database as the version before "for anyone" made it (its own code), with a made-up closet. test_robe_anyone.py opens it with the code of now.
BEGIN TRANSACTION;
CREATE TABLE daily_picks (date TEXT NOT NULL, slot INTEGER NOT NULL, data TEXT NOT NULL,
  created TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (date, slot));
CREATE TABLE day_plans (date TEXT PRIMARY KEY, name TEXT NOT NULL, dress TEXT NOT NULL DEFAULT 'nice');
INSERT INTO "day_plans" VALUES('2026-12-24','Dinner at Nico''s','nice');
CREATE TABLE forecast (id INTEGER PRIMARY KEY CHECK(id = 1), at REAL NOT NULL, data TEXT NOT NULL);
CREATE TABLE item_images (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL, kind TEXT NOT NULL,
  path TEXT NOT NULL, source_url TEXT NOT NULL DEFAULT '', width INTEGER, height INTEGER, made TEXT NOT NULL DEFAULT '');
INSERT INTO "item_images" VALUES(1,1,'main','1-1700000000000.jpg','',NULL,NULL,'');
CREATE TABLE items (id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL DEFAULT 'owned' CHECK(status IN ('owned','wishlist','ordered','returned','retired')),
  brand TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, retailer TEXT NOT NULL DEFAULT '', product_id TEXT NOT NULL DEFAULT '',
  color_code TEXT NOT NULL DEFAULT '', color_name TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT 'top', subcategory TEXT NOT NULL DEFAULT '', layer_role TEXT NOT NULL DEFAULT '',
  fit TEXT NOT NULL DEFAULT '', size TEXT NOT NULL DEFAULT '', fabric TEXT NOT NULL DEFAULT '', weight_gsm REAL,
  warmth INTEGER, formality INTEGER, season TEXT NOT NULL DEFAULT '', care_notes TEXT NOT NULL DEFAULT '',
  purchase_date TEXT NOT NULL DEFAULT '', price REAL, currency TEXT NOT NULL DEFAULT 'USD', store TEXT NOT NULL DEFAULT '',
  order_ref TEXT NOT NULL DEFAULT '', condition TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
  laundry TEXT NOT NULL DEFAULT 'clean', priority REAL, target_price REAL, wish_status TEXT NOT NULL DEFAULT '',
  last_stock_check TEXT NOT NULL DEFAULT '', stock_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now')), watch INTEGER NOT NULL DEFAULT 1, guessed TEXT NOT NULL DEFAULT '', nick TEXT NOT NULL DEFAULT '', wears INTEGER, washed TEXT NOT NULL DEFAULT '', wash_mark INTEGER NOT NULL DEFAULT 0, fits TEXT NOT NULL DEFAULT '', keep_out INTEGER NOT NULL DEFAULT 0);
INSERT INTO "items" VALUES(1,'owned','Northfold','Everyday Tee','','','','White','','top','tee','base','','M','',NULL,1,1,'','','2025-04',24.0,'','','','','','clean',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'formality,layer,warmth','',NULL,'',0,'',0);
INSERT INTO "items" VALUES(2,'owned','','Company polo','','','','Navy','','top','polo','base','','','',NULL,1,2,'','','',NULL,'','','','','work','clean',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'formality,layer,size,warmth','',NULL,'',0,'',0);
INSERT INTO "items" VALUES(3,'owned','','Straight Jeans, Selvedge','','','','Indigo','','bottom','jeans','','','31','',NULL,2,1,'','Cold wash','',NULL,'','','','','','clean',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'formality,warmth','',NULL,'',0,'',0);
INSERT INTO "items" VALUES(4,'owned','Alder','Court Sneakers','','','','White','','shoes','sneakers','','','9','',NULL,2,1,'','','',NULL,'','','','','','clean',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'formality,warmth','',NULL,'',0,'',0);
INSERT INTO "items" VALUES(5,'owned','','Track Boots','','','','Black','','shoes','riding shoes','','','','',NULL,2,1,'','','',NULL,'','','','','','clean',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'formality,size,warmth','',NULL,'',0,'',1);
INSERT INTO "items" VALUES(6,'owned','','Rain Shell','','','','Charcoal','','outer','shell','outer','','','',NULL,2,2,'','','',NULL,'','','','','','dirty',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'formality,layer,size,warmth','',NULL,'',0,'',0);
INSERT INTO "items" VALUES(7,'owned','','Wool Scarf','','','','Gray','','accessory','scarf','','','','',NULL,NULL,NULL,'','','',NULL,'','','','','','clean',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'','',NULL,'',0,'',0);
INSERT INTO "items" VALUES(8,'wishlist','','Linen Shirt','','','','Off white','','top','shirt','','','','',NULL,NULL,NULL,'','','',NULL,'','','','','','clean',2.0,40.0,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'','',NULL,'',0,'',0);
INSERT INTO "items" VALUES(9,'retired','','Old Hoodie','','','','Green','','top','hoodie','','','','',NULL,NULL,NULL,'','','',NULL,'','','','','','clean',NULL,NULL,'','','{}','2026-12-23 17:18:34','2026-12-23 17:18:34',1,'','',NULL,'',0,'',0);
CREATE TABLE jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL CHECK(kind IN ('find','prices')),
  params TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','done','error')),
  result TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT (datetime('now')),
  started TEXT, finished TEXT, tries INTEGER NOT NULL DEFAULT 0);
INSERT INTO "jobs" VALUES(1,'find','{"query": "rain hat"}','done','{"picks": []}','','2026-12-23 17:18:34',NULL,'2026-12-23 17:18:34',1);
INSERT INTO "jobs" VALUES(2,'prices','{"scope": "all"}','error','','','2026-12-23 17:18:34',NULL,'2026-12-23 17:18:34',0);
CREATE TABLE not_together (a INTEGER NOT NULL, b INTEGER NOT NULL, at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (a, b), CHECK(a < b));
INSERT INTO "not_together" VALUES(2,4,'2026-12-23 17:18:34');
CREATE TABLE once (key TEXT PRIMARY KEY, at TEXT NOT NULL DEFAULT (datetime('now')));
INSERT INTO "once" VALUES('k1','2026-12-23 17:18:34');
CREATE TABLE outfit_items (outfit_id INTEGER NOT NULL, item_id INTEGER NOT NULL, slot TEXT NOT NULL DEFAULT '');
INSERT INTO "outfit_items" VALUES(1,1,'');
INSERT INTO "outfit_items" VALUES(1,3,'');
INSERT INTO "outfit_items" VALUES(1,4,'');
INSERT INTO "outfit_items" VALUES(2,1,'');
INSERT INTO "outfit_items" VALUES(2,3,'');
INSERT INTO "outfit_items" VALUES(3,2,'');
INSERT INTO "outfit_items" VALUES(3,3,'');
CREATE TABLE outfits (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, occasion TEXT NOT NULL DEFAULT '',
  min_temp_c REAL, max_temp_c REAL, rating INTEGER, notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')), idea INTEGER NOT NULL DEFAULT 0, look TEXT NOT NULL DEFAULT '', removed INTEGER NOT NULL DEFAULT 0, decided TEXT NOT NULL DEFAULT '', was_idea INTEGER NOT NULL DEFAULT 0);
INSERT INTO "outfits" VALUES(1,'Saturday market','Errands',9.0,19.0,NULL,'Sleeves rolled','2026-12-23 17:18:34',0,'',0,'',0);
INSERT INTO "outfits" VALUES(2,'Skipped one','',NULL,NULL,NULL,'','2026-12-23 17:18:34',2,'',0,'2026-12-23 17:18:34',1);
INSERT INTO "outfits" VALUES(3,'A new idea','',NULL,NULL,NULL,'','2026-12-23 17:18:34',1,'',0,'',1);
CREATE TABLE prefs (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE retailer_sizing (retailer TEXT, category TEXT, fit TEXT, recommended_size TEXT, notes TEXT);
CREATE TABLE review (id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
  brand TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, color_name TEXT NOT NULL DEFAULT '', size TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT 'top', subcategory TEXT NOT NULL DEFAULT '', price REAL, retailer TEXT NOT NULL DEFAULT '',
  order_ref TEXT NOT NULL DEFAULT '', order_date TEXT NOT NULL DEFAULT '', product_id TEXT NOT NULL DEFAULT '',
  qty INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '', email_url TEXT NOT NULL DEFAULT '', image_url TEXT NOT NULL DEFAULT '',
  item_id INTEGER, decided_at TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(retailer, order_ref, name, color_name, size));
INSERT INTO "review" VALUES(1,'pending','','Merino Sweater','Rust','','top','',NULL,'Tidewater','A1','2026-01-05','',1,'','','',NULL,NULL,'2026-12-23 17:18:34');
CREATE TABLE size_profile (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "size_profile" VALUES('top_regular','M');
INSERT INTO "size_profile" VALUES('rule_hem','Just touching the shoe');
CREATE TABLE tags (item_id INTEGER NOT NULL, tag TEXT NOT NULL, PRIMARY KEY (item_id, tag));
CREATE TABLE unworn (trip TEXT PRIMARY KEY, name TEXT NOT NULL, until TEXT NOT NULL, ids TEXT NOT NULL);
CREATE TABLE wear_log (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, outfit_id INTEGER, item_id INTEGER NOT NULL,
  occasion TEXT NOT NULL DEFAULT '', weather_json TEXT NOT NULL DEFAULT '{}', rating INTEGER);
INSERT INTO "wear_log" VALUES(1,'2026-12-20',NULL,1,'','{"felt": 1, "at": 1798046314.6838918}',0);
INSERT INTO "wear_log" VALUES(2,'2026-12-20',NULL,3,'','{"felt": 1, "at": 1798046314.683915}',0);
INSERT INTO "wear_log" VALUES(3,'2026-12-20',NULL,4,'','{"felt": 1, "at": 1798046314.6839228}',0);
INSERT INTO "wear_log" VALUES(4,'2026-12-21',NULL,2,'work','{}',NULL);
INSERT INTO "wear_log" VALUES(5,'2026-12-21',NULL,3,'work','{}',NULL);
CREATE TABLE work_days (date TEXT PRIMARY KEY);
INSERT INTO "work_days" VALUES('2026-12-21');
CREATE INDEX wear_date ON wear_log (date);
CREATE INDEX outfit_pieces ON outfit_items (outfit_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('items',9);
INSERT INTO "sqlite_sequence" VALUES('outfits',3);
INSERT INTO "sqlite_sequence" VALUES('wear_log',5);
INSERT INTO "sqlite_sequence" VALUES('review',1);
INSERT INTO "sqlite_sequence" VALUES('jobs',3);
INSERT INTO "sqlite_sequence" VALUES('item_images',1);
COMMIT;
