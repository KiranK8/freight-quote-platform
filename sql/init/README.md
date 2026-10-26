# sql/init

Not used. Scripts in the container's init folder run only once, when the data volume
is empty, so they cannot apply later changes. The database structure is created and
changed by versioned migrations in `sql/migrations/` instead (see decision 13 in
`docs/decisions.md`).
