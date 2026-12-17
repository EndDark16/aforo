-- Local/CI bootstrap: mirror Neon, where the owner role is NOT a superuser.
CREATE ROLE aforo_owner LOGIN PASSWORD 'aforo_owner' CREATEDB CREATEROLE;
CREATE DATABASE aforo OWNER aforo_owner;
CREATE DATABASE aforo_test OWNER aforo_owner;
\connect aforo
ALTER SCHEMA public OWNER TO aforo_owner;
\connect aforo_test
ALTER SCHEMA public OWNER TO aforo_owner;
