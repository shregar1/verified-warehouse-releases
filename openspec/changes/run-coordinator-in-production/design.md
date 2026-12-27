## Context

See proposal.md for motivation. The architecture does not change: one trusted coordinator process over one DuckDB database that holds a fixed TPC-H snapshot. Since 2026-12-27 that process can be an HTTP server (`server.py`) that wraps the same `Warehouse` object.

The design was prototyped outside the repository first. The numbers below come from that prototype, from earlier drafts of it, or from the code before this change, on a local database file, at SF0.01 unless stated. They were taken on one busy macOS machine, so read timings as orders of magnitude.

The prototype's 45 tests are the 19 existing warehouse tests, the 2 existing server tests, and 24 new ones. They pass with DuckDB 1.4.5 on macOS with Python 3.11.15 and 3.14.3, and in containers on Linux for ARM with Python 3.12.3 and 3.13.5. On DuckDB 1.4.4 all pass but the storage test, which is there to hold decision 2. Of 131 single edits that each remove one fix or guard, 130 make a named test fail, and the survivor is equivalent (decision 6).

## Goals / Non-Goals

**Goals:**
- Storage, restart, and failure behavior that hold over months of refreshes, whether the coordinator serves HTTP for weeks or is started once per refresh.
- No wrong data after a storage failure: what the coordinator serves is what the file holds.
- A server that is safe to expose: bounded work per request, and no read or rebuild without a token once it listens beyond the local machine.
- Verification that cannot be bypassed by forgetting a manual step, and tests that fail when a stated guarantee is removed.
- The smallest change that gets there: no new dependency and one new setting, the access token.

**Non-Goals:**
- Release history or rollback. The snapshot is fixed, so any release can be rebuilt. Recovery is roll-forward.
- A reader interface beyond `count` and `sample`. The server keeps returning what it returns today.
- Settings for threads, workers, or memory. Type hints and lint.
- Several coordinators or live sources. The design note already scopes these out.
- Carrying on after an interrupt inside the same process (decision 4).
- Rebuilding at server start after a deploy changed a product. The next refresh does it (decision 9).
- DuckDB 2.0. The 1.4 line left community support on 2026-11-17 and 2.0 is the supported line, so the move is due, but it is its own change. On 2.0.1 one of the prototype's tests fails: truncating a date to a month returns a timestamp there, which changes the column type of `monthly_commercial_summary.month`. The storage, interrupt, and failed-commit behavior this design depends on would also have to be measured again.
- A hosted database. The server accepts `--db md:...` and this change does not knowingly break that, but nothing here was measured on MotherDuck. See Open Questions.
- TLS, users, or roles. There is one shared token, and TLS belongs to whatever fronts the server.
- A user interface.

## Decisions

### 1. One DuckDB instance for the coordinator's lifetime

`Warehouse.__init__` opens the database once and keeps that connection until `close()`. `connection()` returns a cursor of it. A DuckDB cursor is an independent connection to the same instance, with its own transaction and temporary tables, so builders, publishers, and readers stay as isolated as they are today.

- **Ownership becomes real.** DuckDB's file lock lasts as long as the instance. Today the lock is released between operations, so a second process can run in the gaps: in review, a second process reading in a loop made 74 to 289 coordinator calls fail in six seconds. Held, a second process fails at start with DuckDB's own message, which names the owning PID. Decision 3 depends on this: pins kept in memory are only exact if no other process can use the file.
- **Reads get cheaper.** At SF1, `Reader.count` takes 0.26 ms instead of 16 to 20 ms, because it no longer reopens a 400 MB file. The server pays that reopen on every request today.
- **The open/close race disappears.** The comment at `warehouse.py:84` exists because one thread could open the file while another closed its last handle. No last handle closes while the coordinator runs, so `connection_lock` is deleted.

The path is stored with `os.fspath` instead of `str`. `Warehouse(os.environ.get("WAREHOUSE_DB"), scale)` with the variable unset creates and fills a database named `None` today. It now raises `TypeError`. An empty path raises `ValueError`: DuckDB takes it for a database in memory, which a held instance would serve without an error and lose when the process ends.

`close()` belongs after every other thread has finished. Closing while another thread was inside a statement left that thread waiting forever in 4 to 6 of 12 to 16 runs, with the file still locked. An interrupted `build()` can return while one of its threads is still inside a statement, so a script that closes in a `finally` can hang the same way: 2 of 12 runs with two quick Ctrl-C did, and none without the call. The demo is single-threaded when it closes. The server never calls it (decision 9).

Alternative considered: keep a connection per operation and guard the file with a separate lock file. Rejected: it adds a mechanism where DuckDB already has one, keeps the reopen cost and the race lock, and does not avoid the failure in decision 4, because a server's reads overlap its commits either way.

### 2. DuckDB 1.4.5 first, and the catalog keeps its keys

DuckDB 1.4.4 never merges or drops the row groups of a table that has an index. Every process run that appends to such a table leaves at least one 256 KiB block behind for good, even after the rows are deleted. `verified_artifact` and `release` have primary keys and receive inserts on every refresh, so on 1.4.4 a held instance that prunes would still grow by two blocks per run. Forty restarts, each with a full refresh and a prune, ended at 125 used blocks.

DuckDB 1.4.5, the last release of the 1.4 line, compacts such tables. With it, the same forty restarts stayed at 31 or 32 used blocks, and the file never passed 11.5 MB. The patch release is therefore the first task, and the storage test fails on 1.4.4.

A file that the current code created needs no conversion. Its products are rebuilt once (decision 6) and it stops growing, but blocks that are already lost stay lost: a file with 15 refreshes behind it stayed at 46 MB through 20 more restarts. Deleting such a file and letting the next start build a new one is the way to get the space back.

Alternative considered: create the two tables without keys. Earlier drafts did, and it stops the growth on 1.4.4 as well. Rejected in review: the patch release does the same without touching the catalog, and the keys go on refusing a duplicate id.

### 3. Prune by reachability, with reader pins held in process

`prune()` keeps the artifacts of the active release and of every live reader, and drops all other artifact tables, their verification records, and all release records except the active one. A pin is an entry in a weak map from a live `Reader` to the manifest of its release. The entry disappears when the reader is garbage collected, so readers need no `close()`, and there is no clock, grace period, or tunable. Since one process owns the file (decision 1), in-process pins are exact: after a restart there are no sessions left to protect.

`reader()` reads the active release and registers its pin under the publication lock, and `prune()` holds that lock until it has committed. A prune therefore cannot run between the read and the pin, and nothing can publish an artifact that a prune is dropping. With either rule broken, forced interleavings pinned a release whose tables were gone, or published one with missing tables. One test records that the lock is held at seven points: when a reader reads the active release and pins it, when a publication checks the tables and has committed, and when a prune reads the active release, reads the pins, and has committed. Reader creation waits for a running prune as a result. At SF1, dropping 16 tables took 48 ms and the worst reader open during it took 55 ms.

**Builds are not pinned.** Until publication, a build's new artifacts belong to nobody, so `prune()` drops them. What a failed or abandoned build left therefore goes at the next prune with no bookkeeping at all. The price is that `prune()` belongs between builds. If it runs while a build is in flight, or while a candidate waits to publish, that build fails on a missing table or its publication is refused for missing evidence. Nothing incomplete can publish, because publication checks every table and its evidence under the same lock. Measured with one thread pruning continuously against 332 builds, on both Python versions and both DuckDB versions: 12 builds published with the right rows, 167 were refused at publication, 153 failed while building, no commit failed, and the warehouse published normally afterwards. Nothing in the project prunes during a build: the server holds its refresh lock across prune, build, and publish (decision 9), and the demo prunes after its last publication.

**A reader can outlive its request.** When an unhandled error ends a request, the error holds a traceback, the traceback holds the frame, and the frame holds the reader, so the pin lives until Python's cycle collector happens to run. Measured through the web framework with the collector switched off: 30 reads that failed this way left 30 pins, and 30 successful reads and 30 answers of 404 left none. `prune()` therefore calls `gc.collect()` before it starts, which costs a server process some tens of milliseconds per refresh.

`prune()` drops only tables named `artifact_` plus 32 hexadecimal digits, which is how the coordinator names them. A table that someone created by hand with a similar name stays.

Pins are added under the lock but removed by the garbage collector, on whichever thread drops the last reference, while `prune()` may be walking the map. On CPython 3.11.15 and 3.14.3, eight threads created and dropped 12.8 and 19.1 million pins against 3.8 and 4.1 million concurrent walks without an error.

DuckDB reuses freed blocks, and gives back to the file system only free space at the end of the file. At SF1, pruning took used blocks from 1557 to 1199, and the file stayed at 408 MB over four further full refreshes.

Alternatives considered:
- A grace period by timestamp. Rejected: it needs timestamps and a tunable, and it would break a reader session that outlives the grace period, which the pinned-reader guarantee forbids.
- Keep the last N releases. Rejected: it needs an ordering column, and rollback is a non-goal.
- Prune inside `publish()`. Rejected: publication stays as small as it is, and maintenance keeps its own schedule and failure mode. The demo and the server call `prune()` themselves.
- Pin candidates as well, so that `prune()` can run during a build. An earlier draft did this, and it worked, but it needed four ordering rules and two tests that existed only to hold them. Rejected in review: no caller prunes during a build, and without the pins a prune there fails the build cleanly.
- Give `Reader` a `close()` and unpin there. Rejected: every caller would have to reach it on every error path, and the collection covers the ones that do not.

### 4. A transaction that cannot finish ends the process

**What DuckDB does after a commit fails.** The current handler turns a failed `COMMIT` into "cannot rollback - no transaction is active" and carries on. Reporting the real error is not enough, because an instance that outlives the failure can no longer be trusted. It outlives it whenever any other connection is open, which is always on a held instance (decision 1) and almost always in a server. Measured by failing commits and then using the same instance:

- When the data file cannot grow, the checkpoint that a commit triggers fails. In 2 of 40 trials on DuckDB 1.4.4 and 7 of 120 on 1.4.5, the running coordinator then read 0 rows from `line_financials` in the active release, and after a normal close the next process read 0 rows too.
- When the write-ahead log cannot be written, the next inserted row can be stored garbled, two ids run together into 64 characters: 6 of 12 cases tried on 1.4.4, and 4 of 12 on 1.4.5.
- On a genuinely full 40 MB volume, a transaction whose `COMMIT` had raised was visible to the same process and gone after a restart.

**So whatever stops the last statement ends the process.** `transaction()` sends that statement from a `finally`: `COMMIT` when the block completed, `ROLLBACK` when it did not. If the statement raises anything at all, the handler logs it at `CRITICAL` on the `warehouse` logger and calls `os._exit(70)`. It does not raise, because something would catch it: the web framework would answer 500 and keep serving from the damaged instance. It does not call `sys.exit`, because that closes the database, and closing is what writes the damage into the file. At the moment of the failure the file and its log are still consistent, so the next start recovers from them. No commit is expected to fail in normal operation: publication is serialized, and artifact names and release ids are unique.

**An interrupt counts as a failure.** A Ctrl-C that lands during a failing `COMMIT` hides it. DuckDB's client reports "Query interrupted" instead of its own error, or Python raises the pending `KeyboardInterrupt` on entering the next function. An earlier draft exited only on a DuckDB error, and from a helper function. One Ctrl-C at that moment left it running, and when space came back and the database was closed, the file could not be opened again ("Corrupt database file"): 26 of 44 trials on each DuckDB version. Two details prevent that. The handler catches `BaseException`, and the exit sits in a `finally` in the same function, so nothing has to be entered first. With them, 50 of 50 trials on each version exited 70 and left a file that opens. One test holds both details. It raises from the trace hook that Python calls on entering a function, which is where a pending Ctrl-C appears.

The price is that a Ctrl-C during a healthy commit ends the process with status 70 as well. That commit has usually taken effect, and the next start serves whichever release the file holds.

**A failed rollback is no better.** A write can also fail inside a statement. At SF0.03 `line_financials` no longer fits in one row group, so `CREATE TABLE AS` writes to the data file while it runs. When that file could grow by only a few blocks, the statement failed, the `ROLLBACK` raised DuckDB's fatal error, and from then on the instance answered every statement with "database has been invalidated". A draft that carried on stayed up and served nothing. A `ROLLBACK` can also fail harmlessly, when an interrupt hit `BEGIN` before anything was open. The rule makes no exception for that, because after an interrupt the process has to end anyway.

**After an interrupt, the process has to end.** An interrupt can leave locks held that later work needs. Of 40 processes that each carried on after 60 interrupts, 9 stalled, with Python's import lock or the publication lock never released. Ending is safe: one or two Ctrl-C at random moments of a refresh loop, 90 trials on a healthy disk and 28 on one that kept filling up, left no process hanging, and the file always held a complete release with the right rows. In one of the 90 the interrupt was lost and the process simply carried on until the next one. DuckDB's client looks for pandas and NumPy while it binds parameters, and swallows an interrupt that lands there. The server is not affected while it serves, because uvicorn handles the signals itself.

**Everything else rolls back and propagates.** `BEGIN` is inside the `try` as well: an interrupt inside it can leave a transaction open, and unless a `ROLLBACK` follows, the file stays locked for other processes even after `close()`.

**The restart has to work on the same full disk,** because nothing frees space between the exit and the restart. With the tables of an unfinished refresh in the database and a 4 MB log beside it, both DuckDB versions restarted and served the last acknowledged release with the right row counts, on a full volume and under a limit that forbids every write. After space was freed, the server started with that release still active and refreshed normally. A start that changes nothing helps here, which is why the server prunes only before a build (decision 9). While the disk is still full, the next refresh usually ends the process again with status 70. Under a file-size limit, where not even shrinking a file is allowed, DuckDB can also abort by itself (status -6, nothing logged). A supervisor therefore has to restart the coordinator on any abnormal exit. When a statement fails before it has written anything, the rollback succeeds, the client gets a 500, and the server carries on correctly.

### 5. Manifest from the declared products

`build()` starts from `{name: base.artifacts.get(name) for name in PRODUCTS}` instead of a copy of the base manifest. A removed product drops out. An added one has no artifact, so it has no evidence and is built.

### 6. Verification evidence follows the product's definition

Evidence is keyed on product, source snapshot, and `Product.contract`, an integer that someone has to remember to raise. Reproduced on the current code: after an edit to the query of `daily_region_sales` with the number left alone, a normal build rebuilt nothing, and the next release still served the old definition's 8,585 rows where the new query yields 13,298. Reverting the code has the mirror effect.

`contract` becomes a read-only property: the first 28 bits of the SHA-256 of the product's dependencies, grain, query, and reference query. Any edit to those changes it, the stored evidence stops matching, and the next build rebuilds the product and its descendants. The owner is left out because it does not affect the artifact. Reformatting a query also changes the digest, which costs one rebuild and errs on the safe side. One test asserts that each of the four parts changes the digest and that the owner does not.

28 bits fit the existing `contract INTEGER` column, so the catalog does not change. Existing evidence rows hold `1` and match nothing, so the first build after the upgrade rebuilds every product once. Two definitions of one product share a digest with probability 1 in 268 million. Evidence still records the product name as well. Now that each product's digest differs, that check is redundant, which is why the one surviving mutation, dropping it, is equivalent. It stays as the guard against a digest collision between two products.

Alternatives considered:
- Keep the integer and mix it into the digest. Rejected: a manual bump can express nothing that the definition does not already hold.
- Store the full digest in a text column. Rejected: it needs a catalog change to improve odds that are already negligible.

### 7. TPC-H extension only when generating

The install and load move into the branch that calls `dbgen`. Verified: generation still works there, and an existing database reopens with an empty extension directory and an unreachable extension repository.

### 8. Events through `logging`

`build(log=...)` keeps its hook, because the tests inject faults through it, but its default becomes `logging.getLogger("warehouse").info`. `publish()` and `prune()` log one line each. The demo calls `logging.basicConfig` and drops its output lock and `log` closure, since logging handlers already serialize. A logging handler also does not propagate its own stream errors: with `print`, a closed standard output failed every build at its first line.

### 9. The server prunes before every build, refreshes one at a time, checks a token early, and stops cleanly

**Prune before every build.** A refresh calls `prune()`, then builds and publishes. Whatever an earlier refresh superseded, abandoned, or failed in the middle of is dropped before new work starts. The database therefore holds two generations at most, plus whatever a response in progress has pinned. Pruning after publication would hold one, but a prune failure would then turn a published refresh into an error response, and a refresh that keeps failing would never reach its prune.

`main()` prunes before the first build for the same reason: a first build that dies on every start, killed for memory for example, would otherwise add its tables each time until the disk is full. When the database already has a release, the start writes nothing, and what an unfinished refresh left waits for the next refresh. An earlier draft pruned on every start, and could then not start on a full disk. One test holds this.

**One refresh at a time.** `/refresh` takes a lock without waiting and answers 409 when it is taken. A second build can only lose the publication race, after doing all the work. The stale-base check stays as the backstop for anything else that publishes. Reads do not take this lock.

**Token.** `WAREHOUSE_TOKEN` is read from the process environment, however the deployment puts it there. Nothing in the project loads a `.env` file. Surrounding whitespace is stripped, because a secret read from a file usually ends in a newline that no header can carry. When a token is set, every path but exactly `/health` requires it as a bearer token. Without one, the server refuses a `--host` other than `127.0.0.1`, `::1`, or `localhost` before it opens the database, and otherwise logs a warning at start that any caller that reaches the port can read and refresh.

The check is middleware, so it runs before routing. An earlier draft made it a route dependency, and FastAPI reads and parses the request body before it runs dependencies: unauthenticated bodies of 32 to 96 MB cost about 3.5 times their size in server memory before the 401, and a malformed body got 422 instead of 401. As middleware, a request that announces a 64 MB body gets its 401 within milliseconds with nothing sent, and a complete one leaves server memory unchanged at about 200 MB. The generated documentation pages and unknown paths now need the token too. `/health/`, `//health`, and `/HEALTH` are refused. A percent-encoded spelling of `/health` reaches the health check, which is the same page.

The 401 also closes the connection. uvicorn otherwise reads and discards the rest of the body to keep the connection usable, so four callers without the token could push about 1 GB/s at the server, and the median read went from 6 to 39 ms. With the connection closed it went to 8 ms, or 15 ms when they reconnected each time. A caller whose body is still on its way may then see a broken connection instead of its 401. `/health` answers anyone, but closes the connection of a caller without the token for the same reason. While it kept them open, four such callers pushed about 700 MB/s and the median read went to 41 ms, and one that sent 25,000 health checks and read no answer kept a stopping server up for more than 30 s. Now that server stops in half a second.

The header is compared in constant time, as the bytes the client sent. Comparing text would raise on a non-ASCII header, and it would never match a non-ASCII token. The configured token is turned back into the bytes the environment held, because encoding it as UTF-8 made every request fail, the health check included, when one of those bytes was not valid UTF-8. The scheme must be spelled `Bearer`. HTTP allows other capitalization, but accepting only the usual spelling fails closed.

**Misspelled refresh.** `{"product": ["line_financials"]}` used to count as an empty refresh: it answered 200 with a new release id and rebuilt nothing. The request model now forbids unknown keys, so it answers 422.

**Missing product.** Between a deploy that declares a new product and the next refresh, the active release does not contain it. Reading it failed with a `KeyError` and a 500. It is now answered 404, with the release named in the message. The server does not rebuild at start when a deploy added or changed a product: it keeps serving the last release until someone refreshes, which the README says to do after a deploy.

**Stopping.** On either signal, uvicorn finishes the requests in progress, restores the previous signal handlers, and raises the signal again. With the default action, `SIGTERM` would then kill the process: exit status -15, with the write-ahead log left beside the database. `main()` therefore ignores both signals right before `uvicorn.run`, which handles them itself for as long as it serves. The signal that uvicorn raises again has no effect, `main()` returns, and the interpreter closes the database: exit 0, no log file left, and a refresh that was in flight is answered and is the active release after a restart. One test starts the server as a process, reads from it, and stops it this way.

There is no `close()` in the server. A second Ctrl-C, or the first one after a `SIGTERM`, can make uvicorn return while the refresh's thread is still inside a statement. An earlier draft closed the database in a `finally` at that point, and the process then never exited and kept the file locked: on Python 3.11 with the client still connected, and on 3.14 once it had gone. Without the call, the interpreter waits for its threads, and DuckDB closes the file when the process lets go of it. What a second Ctrl-C does to the refresh depends on Python. On 3.14 it finishes and is answered as long as its client is connected. On 3.11 its client gets an error at once, the product being built is finished, and the refresh then publishes only if that was its last product.

Two earlier versions let a second signal do harm. With `SIGTERM` mapped to Python's interrupt handler, a second signal 0.2 to 0.4 s after the first killed the process while it was closing the file in 17 of 18 trials: status -2 or -15, and the newest release only in the log. Python puts a handled signal back to its default action before it lets go of the database, and leaves an ignored one alone. One signal to the process group of `uv run` did the same, because uv sends it on once more. And when the second signal hit asyncio's clean-up, the worker threads were never told to stop, so the process stayed up with the file locked. Ignoring the signals only after `uvicorn.run` made that state permanent. As it is now, 629 stops with two or three signals all exited 0 on both Python versions. The price is that a stop signal in the few milliseconds before uvicorn takes over is lost, and that a third Ctrl-C does not cut short the wait for a running refresh.

The signals are ignored only when the start-up work is done. Until then the main thread itself runs DuckDB statements and waits for the build's threads, where an interrupt can be lost (decision 4) or has to wait for the build, which takes about 8 s at SF1. Left at its default action until then, `SIGTERM` ended the process at once in 60 of 60 trials on each DuckDB version, and the next start removed what the build had left and published. Linux does not deliver a signal left at its default action to process 1 of a container, so there the start-up runs on until the runtime kills it. The README asks for an init process, which passes the signal on.

`uvicorn.run` gets `workers=1`. When no count is given it reads `WEB_CONCURRENCY`, and with a count above one it refuses to start an app object.

`/health` reads the active release from the database, so it fails once the instance is unusable. The README names it as the liveness check. Nothing listens before the first release is published, so a check that gives up sooner can restart a first start forever, and the README says to allow for it.

Load check: eight threads read products while one client refreshes `line_financials` back to back and another sends an empty refresh every 250 ms.

| | Current server, 30 s, SF0.01 | Proposed, 120 s, SF0.01 | Proposed, 90 s, SF1 |
| --- | --- | --- | --- |
| Reads, all answered 200 | 5,234 | 29,097 | 19,368 |
| Read p99 | 302 ms | 139 ms | 135 ms |
| Rebuilding refreshes published | 5 | 356 | 6 |
| Refreshes built, then rejected as stale | 70 | 0 | 0 |
| Refreshes rejected before building | 0 | 427 | 311 |
| Database file | 10 MB rising to 150 MB | 10.5 to 13.6 MB | 308 rising to 401 MB, then flat |
| Artifact tables at the end | 288 | 8 | 8 |

In the current server the rebuilding client lost 66 of its 71 publication races to the empty refreshes, after building every time. In the proposed server, an SF1 refresh takes 13.6 s under this load, and 7.5 to 8.3 s on an idle server. The table was measured on an earlier draft. With the final code, eight readers and a refresh every half second for 15 s had no failed read, 8 tables at the end, and exit 0. The final code also went through starts, refreshes, both kinds of stop, and the demo on one file at SF1, and every step ended as described here.

Alternatives considered:
- Queue overlapping refreshes. Rejected: waiting requests pile up without bound, and the caller can retry.
- Leave authentication to a proxy. Rejected as the only control: the server would still start open on a public address by mistake.
- Prune on a timer. Rejected: it needs a thread and an interval, and refresh is the only thing that creates garbage.
- Close the database once the refresh lock is free. Rejected: it adds code to do what the interpreter already does on exit.

### 10. Existing tests are made able to fail

A review audited the current tests: 18 of 35 single-line changes to `warehouse.py` left all 19 passing. Twelve of the 18 removed a stated guarantee. The rest are equivalent, or guard states the workflow cannot produce, and get no test. Each edit below was confirmed by reintroducing its fault.

- **Pinned reads.** Every release of a product holds identical rows on a fixed snapshot, so a reader that followed the active release passed every assertion. The pinned-schema test now publishes a release whose values differ and asserts that a fresh reader sees the difference while the pinned one does not.
- **Superseded base.** Both fence tests built their stale candidate while its base was still active, so binding a candidate to whatever is active at the end of the build passed. The stale-race test now also builds from a base that was already replaced.
- **Contract checks.** The fault list gains a renamed column, a retyped column, one row with a null grain key, and one surplus row, and the test asserts that a failed attempt leaves no table behind. A manifest with an undeclared product is asserted to be refused.
- **Squad concurrency.** The test met on the text of the `START` line, before any SQL had run, and passed without its barrier when that text changed. The two builders now meet where their products are verified. The test asserts that both got there and that the publication lock was free, so that a build keeps no reader waiting.
- **Failure before a commit.** The test that stops a publication after it moved the pointer now does the same to a prune, and asserts that neither reported success.
- **Memory exhaustion.** At its 2MB limit DuckDB fails in the first catalog query, before any build starts, and an instance that is already warm refuses to go that low at all. At 16MB, on the instance in use and without a reopen, the failure lands inside a product build, leaves no evidence, and the same instance then rebuilds and publishes. That is the behavior a held instance has to have, so the test asserts it and that a build had started. This edit ships with decision 1, because the old test cannot pass on a held instance.
- **Crash inside a build.** The first process-exit test died after a completed build, which the second such test covers. Its child now dies inside a build transaction, which nothing covered.
- **Two guards no test reached.** An undeclared product name in `build()`, and reopening a database at another scale.
- **The demo and the server.** No test ran `demo.py` or `server.py` as a program: a call to a method that does not exist left the suite green. One test each now runs them at SF0.01 in a child process.
- **Working directory.** The child processes imported the project through the caller's working directory, so the two process-exit tests failed when the suite was started from anywhere else. Every child process now runs in the test file's directory.

### 11. CI and packaging

One workflow runs `uv run --locked python -m unittest -v` on Python 3.11 and 3.14, the oldest and newest that the lock file has DuckDB wheels for. The matrix version is passed to `setup-uv` as `python-version`. Without that, both legs would run whichever interpreter uv picks. The suite includes the server and the demo, so CI needs no separate smoke step. Both actions are pinned by commit SHA: `astral-sh/setup-uv` publishes no moving major tag, and its README pins the same way. OpenSpec validation stays a local step, since running it in CI would add a Node toolchain.

`requires-python` gains an upper bound, `<3.15`: without a wheel, a newer interpreter would try to compile DuckDB. `.gitignore` ignores `*.duckdb*`, which also covers the spill directory DuckDB creates beside a database.

## Risks / Trade-offs

- [A commit or rollback that does not finish now stops the process, where it used to raise] → Run the coordinator under a supervisor that restarts it on any abnormal exit. A stopped process serves nothing wrong, and the restart serves the last complete release.
- [Between a failed commit and the exit, about a millisecond, another thread can still read the release that was not stored] → Closing that window would make every read wait for every commit. The window was weeks before.
- [On a disk that stays full, a refresh usually ends the server again, and reads stop for the length of a restart] → It logs why, unless DuckDB aborts by itself, and it serves the last release in between. A server that has no release yet cannot start there at all, and if not even 12 KB were free, the file it began has to be deleted before the next start.
- [DuckDB can fail a commit although the disk is fine. With a checkpoint forced at almost every commit (`checkpoint_threshold` at 1KB) while three or four threads read, 8 of about 8,400 refreshes ended with an internal DuckDB error. At the default setting, which this change keeps, none of 4,360 refreshes with about 2,400 checkpoints did] → It ends like any failed commit: status 70, and the next start serves the last complete release. So status 70 does not always mean a full disk.
- [An ad-hoc tool such as the DuckDB CLI can no longer open the file while the coordinator runs] → This is the ownership assumption the README already states, now enforced. Inspect after `close()`, or through the server.
- [Commits reach the main file only at a checkpoint, so a copy of the file taken while the coordinator runs is not a consistent backup] → Copy it after `close()` or after the server has stopped, together with the `.wal` file if there is one beside it. After a kill, an exit with status 70, or a stop on a full disk, the newest releases are only in that log, and a copy without it opens and serves an older release or none. The reverse is a trap too: a copy put back beside the log of the file it replaces served the newer release again in 4 of 4 trials, and with another checkpoint in between the start failed while replaying that log. A restore therefore replaces both files. The README says so.
- [DuckDB's lock is lost when the process that holds the database opens the file another way, for example to copy it, and closes it again. A second process then opened the live file, on macOS and on Linux] → Nothing here opens the file itself. The README forbids it, and a copy made by another process is harmless to the lock.
- [The process keeps the memory its builds used, and a held instance keeps its buffer pool] → Size the machine for the build. At SF1 the coordinator stayed between 4.1 and 4.3 GB resident from the second refresh to the tenth, of which DuckDB accounted for 345 MB, about the size of the tables. The current code holds 2.7 to 3.8 GB over the same ten refreshes. At SF0.01, 2,000 refresh-and-prune cycles levelled off at 351 MB after the first 1,000. No memory limit is set: with 1 GB, the SF1 build fails in verification.
- [Pins belong to one `Warehouse` object. A second object on the same file in the same process could prune what the first one's readers hold] → Unsupported, as it already is for the publication lock. The README says one `Warehouse` per database.
- [A reader that something keeps alive after its request, for example an exception that the caller stored, keeps the artifacts of its release unpruned] → It errs toward keeping data. The prune after the reference is gone collects it.
- [A refresh that fails after writing a large table keeps that table's space until DuckDB's next checkpoint, and `prune()` cannot free it. A checkpoint does nothing while the log is empty, and neither a rolled-back build nor a prune that drops nothing writes to the log. Tables of more than one row group are affected, so only `line_financials`, at about 42 MB per failure at SF1] → The next refresh that publishes `line_financials` brings the space back, and so does a restart. The README says to restart a server whose refreshes keep failing. A fix in the code would commit the table before it is verified, or checkpoint in `prune()`, the statement that does the damage on a full disk (decision 4).
- [The file may never shrink] → Freed blocks are reused, so the high-water mark is what matters. Shrinking on purpose means copying the database, which is not automated.
- [Evidence does not record the DuckDB version that produced it, so artifacts verified under one engine are trusted under the next] → Refresh the root product after changing the engine. The move to 2.0 has to decide whether that becomes automatic.
- [The suite has run on Linux only for ARM. The memory test's 16MB limit depends on DuckDB's accounting] → The first CI run settles both on x86-64, and the memory test fails loudly in either direction.
- [A refresh request is answered only when its build ends, about 8 s at SF1 on an idle server and 13.6 s under the load above] → Clients need a timeout above the build time. An impatient retry now gets 409 instead of starting a second build.
- [The server limits neither connections nor slow clients. 768 silent connections used up its file descriptors, and a caller with the token that never finishes its request body, or a connection accepted just as the stop begins, can hold up a normal stop] → Limits belong to the proxy in front, which TLS needs anyway. The supervisor kills a stop that takes too long, and the next start recovers.
- [The token is one shared secret, sent on every request] → Put TLS in front of the server whenever it leaves the machine. Changing the token means restarting the server.
- [A server behind a proxy on the same machine listens locally and so starts without a token] → It logs a warning at start, and the README says to set the token whenever anything forwards to the port.
- [The weak pin map was exercised only on interpreters with a global lock] → Free-threaded Python is not a target, and `pyproject.toml` does not select it.
- [The pinned DuckDB line is out of community support, and MotherDuck's lifecycle page says it blocks 1.4 clients from March 2027] → Named as the next change. This one stays on the line it was measured on.

## Migration Plan

Nothing has to be converted. The first build on an existing file rebuilds every product, because stored evidence carries the old contract number.

Callers must call `close()` before another process needs the file, must configure `logging` to see events that `print` used to show, and can no longer pass `contract=` to `Product`. Whoever runs the coordinator for long must restart it when it exits abnormally, and should kill it when a stop takes too long. Whoever runs the server on a non-local `--host` must set `WAREHOUSE_TOKEN` first, or it will not start, and clients of a server with a token must send it on every path but `/health`, the documentation pages included.

To roll back, revert the commit. The earlier code opens a file this version wrote and rebuilds every product once in turn.

## Open Questions

None for a local database file, which is all this change covers. Running against MotherDuck is a separate question that this change neither answers nor depends on: on 2026-12-27 a connection to a MotherDuck database succeeded, and nothing has been built there. Before that is called production-ready, these have to be measured on a scratch database there:

- Can `dbgen` fill a hosted database, and how long does it take at the chosen scale?
- Where does verification run? It materializes the reference query into a temporary table, and a temporary table may live on the client.
- Do `prune()` and the multi-statement transactions behave the same, and how long does `prune()` hold the publication lock when every drop is a network call?
- What does a failed commit leave behind there? Decision 4 relies on a local file and its log being consistent at that moment.
- What stops a second coordinator? There is no file lock, and decision 3 relies on one.
- Does a connection held for days survive idle periods?
- How is dropped data billed?
