-- Counting plays reads only an index now, instead of also looking up each play in the table. The
-- first columns are the same as before, so all other queries still use them.
DROP INDEX plays_name;
DROP INDEX plays_date;
DROP INDEX plays_station_date;
CREATE INDEX plays_name ON plays (radio_name_id, started_at, station_id, local_date);
CREATE INDEX plays_date ON plays (local_date, radio_name_id, station_id, started_at);
CREATE INDEX plays_station_date ON plays (station_id, local_date, radio_name_id, started_at);
