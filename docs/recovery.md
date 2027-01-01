# PostgreSQL backup and recovery runbook

Back up before every migration. Choose frequency, retention, encryption and recovery objectives
with the owner. A suggested initial exercise is nightly logical backups and monthly restore
drills. Logical dumps alone provide no point-in-time recovery. Use managed PITR or archived WAL
if the permitted loss is smaller than the backup interval.

## Native tools

Install PostgreSQL client binaries matching the server major version. Use an authenticated,
trusted operator environment. `python -m tools.recovery backup backups/atlas-YYYYMMDD.dump`
uses `DATABASE_URL`, creates a new custom-format archive, refuses overwrite and verifies its
table of contents. Create the protected parent directory first. Avoid passwords in command lines.
For remote databases configure libpq CA verification and connection settings separately.
Encrypt and checksum the archive before copying to independent restricted storage.

`python -m tools.recovery verify backups/atlas-YYYYMMDD.dump` restores into a **new local**
`atlas_lab_…` database, checks revision, offering, embedding and user counts and drops that
temporary database. Use only trusted archives in a dedicated isolated recovery cluster.
The verifier requires a local `DATABASE_URL`, CREATEDB and pgvector installation privileges.
Compare the counts with the backup manifest. `python -m tools.recovery drill` creates a
synthetic source and separate destination; it never backs up live account records.

## Compose backup

Use unique filenames and copy immediately to protected storage. Avoid PowerShell binary
redirection. Examples use the default Compose project; keep `-p` consistent if overridden.

```sh
docker compose --env-file .env.compose exec -T db pg_dump -U postgres -d atlas -Fc --no-acl -f /tmp/atlas-preupgrade.dump
docker compose --env-file .env.compose exec -T db pg_restore --list /tmp/atlas-preupgrade.dump
docker compose --env-file .env.compose cp db:/tmp/atlas-preupgrade.dump ./backups/atlas-preupgrade.dump
```

After confirming the encrypted off-host copy, remove the temporary container copy. Back up
the environment, role definitions, image digests, proxy configuration, certificate storage and
infrastructure settings separately. A database dump excludes passwords for cluster roles.
Recreate roles using protected configuration; do not commit it. Redis has no authoritative jobs.

## Restore or failed deployment

1. Stop writes and workers, retain the failed volume and logs, take a fresh backup if possible.
   Preserve old images and configuration. Never run `down -v` during recovery.
2. Create an isolated PostgreSQL cluster with matching pgvector binaries, recreate the application
   role, create a **new empty** database and enable vector. Restore a trusted dump with an
   authorized operator. Example using libpq environment credentials and a new target:

   ```sh
   createdb -O atlas atlas_recovered
   psql -d atlas_recovered -c 'CREATE EXTENSION IF NOT EXISTS vector'
   pg_restore --exit-on-error --single-transaction --no-owner --no-acl --role=atlas -d atlas_recovered backups/atlas-preupgrade.dump
   ```

   The connecting role must be able to assume `atlas`. For managed services verify extension
   ownership and privileges on a rehearsal database first.
3. Check `alembic_version`, record counts, representative private workflows, search vectors and
   foreign-key integrity. Reconcile queued jobs, provider charges, pending notifications and
   revoked accounts before allowing workers to resume. Rotate signing keys after restoring old
   session state. Run the matching API image against the restored database in isolation.
4. For an upgrade run `alembic upgrade head` and `alembic check` once. If migrations failed,
   inspect `alembic current` before retrying. For a V8-only rollback, rehearse
   `alembic downgrade 91f00e55e4c4` on a copy. This drops session versions and two indexes;
   rotate keys and deploy the compatible V7 image. Earlier downgrades can destroy data.
   Prefer switching to a tested restored copy over destructive rollback.
5. Change the protected database connection, verify `/api/v1/health`, a login, private-resource
   isolation and a mock job. Resume traffic gradually, monitor errors and keep the old volume
   until sign-off. Record measured recovery time and any lost writes.
