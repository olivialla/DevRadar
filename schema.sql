-- DevRadar SQLite V1.0, empty file only. Includes Alembic revision.
PRAGMA foreign_keys=ON;
PRAGMA journal_mode=WAL;
BEGIN TRANSACTION;
CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL, 
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
INSERT INTO "alembic_version" VALUES('0002');
CREATE TABLE favorites (
    id INTEGER PRIMARY KEY NOT NULL,
    telegram_id BIGINT NOT NULL,
    repository_id INTEGER NOT NULL REFERENCES repositories(id),
    report_date DATE NOT NULL REFERENCES daily_reports(report_date),
    slot INTEGER NOT NULL,
    CONSTRAINT uq_favorite UNIQUE (telegram_id, repository_id)
);
CREATE INDEX ix_favorite_list ON favorites (telegram_id, id);
CREATE TABLE analysis_cache (
	repository_id INTEGER NOT NULL, 
	analysis_json JSON NOT NULL, 
	model VARCHAR(200) NOT NULL, 
	created_at DATETIME NOT NULL, 
	expires_at DATETIME NOT NULL, 
	id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(repository_id) REFERENCES repositories (id), 
	CONSTRAINT uq_model UNIQUE (repository_id, model)
);
CREATE TABLE daily_reports (
	report_date DATE NOT NULL, 
	report_json JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (report_date)
);
CREATE TABLE deliveries (
	user_id INTEGER NOT NULL, 
	report_date DATE NOT NULL, 
	slot INTEGER NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	updated_at DATETIME NOT NULL, 
	id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(report_date) REFERENCES daily_reports (report_date), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	CONSTRAINT uq_slot UNIQUE (user_id, report_date, slot)
);
CREATE TABLE push_history (
	user_id INTEGER NOT NULL, 
	repository_id INTEGER NOT NULL, 
	report_date DATE NOT NULL, 
	push_status VARCHAR(16) NOT NULL, 
	pushed_at DATETIME NOT NULL, 
	id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(report_date) REFERENCES daily_reports (report_date), 
	FOREIGN KEY(repository_id) REFERENCES repositories (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	CONSTRAINT uq_sent UNIQUE (user_id, report_date, repository_id)
);
CREATE TABLE repositories (
	full_name VARCHAR(150) NOT NULL, 
	url VARCHAR(200) NOT NULL, 
	description TEXT, 
	language VARCHAR(128), 
	stars INTEGER, 
	forks INTEGER, 
	updated_at DATETIME NOT NULL, 
	id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (full_name)
);
CREATE TABLE users (
	telegram_id BIGINT NOT NULL, 
	chat_id BIGINT NOT NULL, 
	subscribed BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (telegram_id)
);
CREATE INDEX ix_active ON users (subscribed, id);
CREATE INDEX ix_analysis_cache_expires_at ON analysis_cache (expires_at);
CREATE INDEX ix_history_date_repo ON push_history (report_date, repository_id);
COMMIT;
