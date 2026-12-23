-- Made by the server from before the settings for anyone (branch `pages`), with made-up data. The columns that were called after one bank's programme are called bank_ here;
-- the migration finds them by their endings (portal_columns() in server.py).
BEGIN TRANSACTION;
CREATE TABLE booking_files (id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER NOT NULL, name TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT '', file TEXT NOT NULL, pic TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,
            added TEXT NOT NULL DEFAULT '', gone TEXT NOT NULL DEFAULT '');
INSERT INTO "booking_files" VALUES(1,1,'Ticket.pdf','pdf','0123456789abcdef01234567.pdf','',100,'2026-12-01','');
CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, trip_id INTEGER NOT NULL,
            kind TEXT NOT NULL DEFAULT 'other', title TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL DEFAULT '',
            place TEXT NOT NULL DEFAULT '', start TEXT NOT NULL DEFAULT '', end TEXT NOT NULL DEFAULT '',
            confirmation TEXT NOT NULL DEFAULT '', total_usd REAL, cancel_by TEXT NOT NULL DEFAULT '',
            refundable INTEGER NOT NULL DEFAULT 0, url TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual',
            notes TEXT NOT NULL DEFAULT '', watch TEXT NOT NULL DEFAULT '{}', created TEXT NOT NULL DEFAULT (datetime('now')), address TEXT NOT NULL DEFAULT '', address_local TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '');
INSERT INTO "bookings" VALUES(1,1,'train','Lisbon to Sintra','','','2027-03-08T09:00','2027-03-08T09:40','AB12',5.0,'',0,'','manual','','{}','2026-12-23 17:27:21','','','');
CREATE TABLE closet (id INTEGER PRIMARY KEY, short TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT '', pic TEXT NOT NULL DEFAULT '', w INTEGER, h INTEGER, src TEXT NOT NULL DEFAULT '',
            gone TEXT NOT NULL DEFAULT '');
INSERT INTO "closet" VALUES(5,'Blue shirt','','','top','','',NULL,NULL,'','');
CREATE TABLE holidays (date TEXT PRIMARY KEY, name TEXT NOT NULL);
INSERT INTO "holidays" VALUES('2027-03-26','Good Friday');
INSERT INTO "holidays" VALUES('2027-03-29','Easter Monday');
CREATE TABLE hotels (id INTEGER PRIMARY KEY AUTOINCREMENT, trip_id INTEGER NOT NULL,
            stay INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL, area TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
            direct_total REAL, direct_nightly REAL, cancel TEXT NOT NULL DEFAULT '', rating TEXT NOT NULL DEFAULT '',
            edit TEXT NOT NULL DEFAULT 'unknown', bank_brand TEXT NOT NULL DEFAULT '', why TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '', sources TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'new',
            bank_cash REAL, bank_points INTEGER, bank_checked TEXT NOT NULL DEFAULT '', bank_note TEXT NOT NULL DEFAULT '',
            deals TEXT NOT NULL DEFAULT '', job_id INTEGER, created TEXT NOT NULL DEFAULT (datetime('now')), bank_for TEXT NOT NULL DEFAULT '');
INSERT INTO "hotels" VALUES(1,1,0,'Casa Azulejo','Alfama','https://example.com',900.0,100.0,'','','yes','Example Brand','Quiet.','','[]','liked',310.0,20000,'','with breakfast','',NULL,'2026-12-23 17:27:21','2027-03-05 2027-03-14');
CREATE TABLE ideas (id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', country_iso TEXT NOT NULL DEFAULT '',
                window_start TEXT NOT NULL DEFAULT '', window_end TEXT NOT NULL DEFAULT '',
                fly_into TEXT NOT NULL DEFAULT '', getting_there TEXT NOT NULL DEFAULT '',
                event_name TEXT NOT NULL DEFAULT '', event_dates TEXT NOT NULL DEFAULT '',
                event_url TEXT NOT NULL DEFAULT '', event_lang TEXT NOT NULL DEFAULT '',
                event_summary TEXT NOT NULL DEFAULT '', neighborhood TEXT NOT NULL DEFAULT '',
                food TEXT NOT NULL DEFAULT '', drinks TEXT NOT NULL DEFAULT '', why TEXT NOT NULL DEFAULT '',
                sources TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'new',
                created TEXT NOT NULL DEFAULT (datetime('now')), kind TEXT NOT NULL DEFAULT '', holiday TEXT NOT NULL DEFAULT '', fly_out TEXT NOT NULL DEFAULT '', fly_back TEXT NOT NULL DEFAULT '', tracked INTEGER NOT NULL DEFAULT 0, event_from TEXT NOT NULL DEFAULT '', event_to TEXT NOT NULL DEFAULT '', date_status TEXT NOT NULL DEFAULT '', official_url TEXT NOT NULL DEFAULT '', look_again TEXT NOT NULL DEFAULT '', date_note TEXT NOT NULL DEFAULT '', dates_checked TEXT NOT NULL DEFAULT '');
INSERT INTO "ideas" VALUES(1,'Short one','Lisbon','PRT','2027-05-28','2027-05-31','LIS','','','','','','','','','','','[]','liked','2026-12-23 17:27:21','short','Summer','','',0,'','','','','','','');
INSERT INTO "ideas" VALUES(2,'Long one','Lisbon','PRT','2027-06-04','2027-06-12','LIS','','','','','','','','','','','[]','liked','2026-12-23 17:27:21','long','Summer','','',0,'','','','','','','');
INSERT INTO "ideas" VALUES(3,'Very long one','Lisbon','PRT','2027-08-06','2027-08-20','LIS','','','','','','','','','','','[]','liked','2026-12-23 17:27:21','long','Summer','','',0,'','','','','','','');
CREATE TABLE jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
                idea_id INTEGER, trip_id INTEGER, params TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
                result TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
                created TEXT NOT NULL DEFAULT (datetime('now')), started TEXT, finished TEXT, auto INTEGER NOT NULL DEFAULT 0, tries INTEGER NOT NULL DEFAULT 0);
INSERT INTO "jobs" VALUES(1,'prep',NULL,1,'{"fly_out": "2027-03-05", "fly_back": "2027-03-14"}','done','{"status": "ok", "packing": [{"category": "Clothes", "items": [{"item": "Socks", "qty": "5"}]}]}','','2026-12-01 10:00:00',NULL,'2026-12-01 10:05:00',0,0);
INSERT INTO "jobs" VALUES(2,'brief',NULL,1,'{"mode": "initial"}','done','{"status": "ok", "places": [{"name": "Bar Azul", "kind": "bar", "city": "Lisbon"}]}','','2026-12-01 10:00:00',NULL,'2026-12-01 10:05:00',0,0);
INSERT INTO "jobs" VALUES(3,'itinerary',NULL,1,'{}','done','{"status": "ok", "lowest_usd": 390, "direct_usd": 402}','','2026-12-01 10:00:00',NULL,'2026-12-01 10:05:00',0,0);
CREATE TABLE marks (trip_id INTEGER NOT NULL, list TEXT NOT NULL, item TEXT NOT NULL, value TEXT NOT NULL, at TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT '', local TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', country_iso TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (trip_id, list, item));
INSERT INTO "marks" VALUES(1,'place','Bar Azul','loved','2026-12-02 10:00','','','Lisbon','');
CREATE TABLE onsite_days (date TEXT PRIMARY KEY, note TEXT NOT NULL DEFAULT '');
INSERT INTO "onsite_days" VALUES('2027-03-04','Team day');
CREATE TABLE pics (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, big TEXT NOT NULL DEFAULT '',
            small TEXT NOT NULL DEFAULT '', w INTEGER, h INTEGER, title TEXT NOT NULL DEFAULT '', author TEXT NOT NULL DEFAULT '', license TEXT NOT NULL DEFAULT '',
            license_url TEXT NOT NULL DEFAULT '', page_url TEXT NOT NULL DEFAULT '', shown INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL DEFAULT '');
INSERT INTO "pics" VALUES(1,'idea:1',0,'a.webp','b.webp',NULL,NULL,'','','','','',1,'');
CREATE TABLE places (name TEXT NOT NULL, city TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'place', lat REAL, lon REAL,
            cc TEXT NOT NULL DEFAULT '', tz TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '', local_name TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '', hours TEXT NOT NULL DEFAULT '', osm TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT 'unknown',
            checked TEXT NOT NULL DEFAULT '', PRIMARY KEY (name, city));
INSERT INTO "places" VALUES('Lisbon, Portugal','','city',38.72,-9.14,'','Europe/Lisbon','','','','','','found','2026-12-01');
CREATE TABLE risk_cache (key TEXT PRIMARY KEY, fetched REAL NOT NULL, body TEXT NOT NULL);
CREATE TABLE risk_calls (day TEXT PRIMARY KEY, n INTEGER NOT NULL);
CREATE TABLE risk_quota (id INTEGER PRIMARY KEY CHECK (id = 1), at TEXT, headers TEXT);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "settings" VALUES('home_city','"Leeds"');
INSERT INTO "settings" VALUES('home_airports','["LBA"]');
INSERT INTO "settings" VALUES('hours_per_day','7.5');
INSERT INTO "settings" VALUES('pto_per_year','187.5');
INSERT INTO "settings" VALUES('paydays_per_year','12');
INSERT INTO "settings" VALUES('pto_cap','300');
INSERT INTO "settings" VALUES('pto_balance','60');
INSERT INTO "settings" VALUES('sick_per_year','37.5');
INSERT INTO "settings" VALUES('sick_balance','15');
INSERT INTO "settings" VALUES('balance_as_of','"2026-11-02"');
INSERT INTO "settings" VALUES('sick_reset_date','"2027-04-01"');
INSERT INTO "settings" VALUES('sick_after','"03-20"');
INSERT INTO "settings" VALUES('payday_anchor','"2026-11-27"');
INSERT INTO "settings" VALUES('payday_every_days','14');
INSERT INTO "settings" VALUES('payday_overrides','{}');
INSERT INTO "settings" VALUES('reserve_hours','15');
INSERT INTO "settings" VALUES('plan_year','2027');
INSERT INTO "settings" VALUES('wfh_travel','true');
INSERT INTO "settings" VALUES('land_and_work','true');
INSERT INTO "settings" VALUES('passport_expires','"2031-02-03"');
INSERT INTO "settings" VALUES('bank_points','41000');
INSERT INTO "settings" VALUES('edit_credits_left','1');
CREATE TABLE trips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
                use_sick INTEGER NOT NULL DEFAULT 1, notes TEXT NOT NULL DEFAULT '',
                created TEXT NOT NULL DEFAULT (datetime('now')), country_iso TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', fly_out TEXT NOT NULL DEFAULT '', fly_back TEXT NOT NULL DEFAULT '', cal_event TEXT NOT NULL DEFAULT '', itinerary_url TEXT NOT NULL DEFAULT '', itinerary_label TEXT NOT NULL DEFAULT '', prep_places TEXT NOT NULL DEFAULT '', my_deadlines TEXT NOT NULL DEFAULT '[]', pack_prefs TEXT NOT NULL DEFAULT '{}', stays TEXT NOT NULL DEFAULT '[]', hotel_prefs TEXT NOT NULL DEFAULT '{}', bank_flight TEXT NOT NULL DEFAULT '{}', ticks TEXT NOT NULL DEFAULT '{}', idea_id INTEGER, pack_own TEXT NOT NULL DEFAULT '{}', gaps_hidden TEXT NOT NULL DEFAULT '[]', rides TEXT NOT NULL DEFAULT '{}', forecast TEXT NOT NULL DEFAULT '{}', wear_pics TEXT NOT NULL DEFAULT '{}', home_done INTEGER NOT NULL DEFAULT 0);
INSERT INTO "trips" VALUES(1,'Lisbon: spring','2027-03-06','2027-03-14',1,'Bring a hat.','2026-12-23 17:27:21','PRT','Lisbon','2027-03-05','2027-03-14','','https://www.google.com/travel/flights/booking?tfs=AAAAAAAAAAAAAAAAAAAAAAAA&hl=en&gl=us&curr=USD','by day','','[]','{"bag": "carryon"}','[{"id": 0, "place": "Lisbon, Portugal", "check_in": "2027-03-05", "check_out": "2027-03-14"}]','{"budget": 180, "style": "upscale", "notes": "quiet"}','{"cash": 420, "points": 30000, "checked": "2026-12-01", "url": ""}','{"pack": [{"item": "Socks", "qty": "5"}]}',1,'{}','[]','{}','{}','{}',0);
CREATE TABLE visited (id INTEGER PRIMARY KEY AUTOINCREMENT, place TEXT NOT NULL,
                country_iso TEXT NOT NULL DEFAULT '', visits INTEGER NOT NULL DEFAULT 1,
                last_visit TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '');
INSERT INTO "visited" VALUES(8,'Porto','PRT',2,'2025-05','Tiles');
CREATE INDEX files_booking ON booking_files (booking_id);
CREATE INDEX pics_key ON pics (key);
CREATE INDEX jobs_trip ON jobs (trip_id, kind, id);
CREATE INDEX jobs_idea ON jobs (idea_id, id);
CREATE INDEX jobs_status ON jobs (status);
CREATE INDEX hotels_trip ON hotels (trip_id, stay);
CREATE INDEX bookings_trip ON bookings (trip_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('visited',8);
INSERT INTO "sqlite_sequence" VALUES('ideas',3);
INSERT INTO "sqlite_sequence" VALUES('trips',1);
INSERT INTO "sqlite_sequence" VALUES('hotels',1);
INSERT INTO "sqlite_sequence" VALUES('bookings',1);
INSERT INTO "sqlite_sequence" VALUES('booking_files',1);
INSERT INTO "sqlite_sequence" VALUES('jobs',3);
INSERT INTO "sqlite_sequence" VALUES('pics',1);
COMMIT;
