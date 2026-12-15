# Find My Device (Reperio)

Find, ring and lock a lost phone running Phosh. Reperio speaks the
protocol of [FMD](https://fmd-foss.org), so the FMD Server and its web
interface can be used as the backend.

Early stage: the app skeleton runs (`bin/reperio`, `bin/reperio --service`);
the FMD client is not implemented yet. The design knowledge is in
[docs/index.md](docs/index.md).

Development: `PYTHONPATH=../phosh-toolkit/lib pytest`. Support
development: <https://liberapay.com/suitably>.

Licence: GPL-3.0-or-later.
