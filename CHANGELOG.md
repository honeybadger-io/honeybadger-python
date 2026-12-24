# Change Log
All notable changes to this project will be documented in this file. See [Keep a
CHANGELOG](http://keepachangelog.com/) for how to update this file. This project
adheres to [Semantic Versioning](http://semver.org/).

## [1.3.1](https://github.com/honeybadger-io/honeybadger-python/compare/v1.3.0...v1.3.1) (2026-12-24)


### Bug Fixes

* avoid quadratic regex cost (and inflated query durations) from default db query exclusions ([#282](https://github.com/honeybadger-io/honeybadger-python/issues/282)) ([5e22fc8](https://github.com/honeybadger-io/honeybadger-python/commit/5e22fc8beb82925417c37c5d7d70965b68a7fb0a))
* cut down a notice that is too large for the API ([#292](https://github.com/honeybadger-io/honeybadger-python/issues/292)) ([52b0292](https://github.com/honeybadger-io/honeybadger-python/commit/52b0292bce20fd296ad8cffa9fde3a5495e94c65))
* don't evaluate lazy objects when copying local variables ([#289](https://github.com/honeybadger-io/honeybadger-python/issues/289)) ([dae90bc](https://github.com/honeybadger-io/honeybadger-python/commit/dae90bc4f6eefd9fe1ab66e324fe9d78e773d02b))
* filter local variables on a copy ([#288](https://github.com/honeybadger-io/honeybadger-python/issues/288)) ([f85c4cc](https://github.com/honeybadger-io/honeybadger-python/commit/f85c4ccb149f6659a6f9c74849c846e4da3fd6ab)), refs [#198](https://github.com/honeybadger-io/honeybadger-python/issues/198) [#287](https://github.com/honeybadger-io/honeybadger-python/issues/287)
* filter request data again before a notice is sent ([#290](https://github.com/honeybadger-io/honeybadger-python/issues/290)) ([75de7cb](https://github.com/honeybadger-io/honeybadger-python/commit/75de7cb3c6956552d294b85e474a63b37e0d1153))
* log errors from sending a notice instead of raising them ([#291](https://github.com/honeybadger-io/honeybadger-python/issues/291)) ([4231d16](https://github.com/honeybadger-io/honeybadger-python/commit/4231d16f9222d2c70d6f09ae6e265143b2793254))
* match whole table names in default db query exclusions ([#285](https://github.com/honeybadger-io/honeybadger-python/issues/285)) ([d6550de](https://github.com/honeybadger-io/honeybadger-python/commit/d6550deaa951f5ab724e1a9e2e3212180e60cf51)), refs [#283](https://github.com/honeybadger-io/honeybadger-python/issues/283)
* never raise from db instrumentation into the application ([#286](https://github.com/honeybadger-io/honeybadger-python/issues/286)) ([4cb6286](https://github.com/honeybadger-io/honeybadger-python/commit/4cb62868c0187ac29443d1ded6db3e89fb45e854)), refs [#284](https://github.com/honeybadger-io/honeybadger-python/issues/284)


### Documentation

* trim README and point to docs site ([#276](https://github.com/honeybadger-io/honeybadger-python/issues/276)) ([f85f978](https://github.com/honeybadger-io/honeybadger-python/commit/f85f9784e5023be027ba15b753488d86528a8d8e))

## [1.3.0](https://github.com/honeybadger-io/honeybadger-python/compare/v1.2.4...v1.3.0) (2026-07-20)


### Features

* add support for Oban ([#261](https://github.com/honeybadger-io/honeybadger-python/issues/261)) ([bfc0eb0](https://github.com/honeybadger-io/honeybadger-python/commit/bfc0eb0e5bab491a37c6a45c1358824a83a1991a))

## [1.2.4](https://github.com/honeybadger-io/honeybadger-python/compare/v1.2.3...v1.2.4) (2026-07-03)


### Bug Fixes

* **config:** typecast float env vars; keep events worker alive on bad config ([#266](https://github.com/honeybadger-io/honeybadger-python/issues/266)) ([4b6eac3](https://github.com/honeybadger-io/honeybadger-python/commit/4b6eac36090e96ecb356d98d1b1263dfebf12e70))

## [1.2.3](https://github.com/honeybadger-io/honeybadger-python/compare/v1.2.2...v1.2.3) (2026-05-29)


### Bug Fixes

* project_root="/" mangling backtrace file paths ([#262](https://github.com/honeybadger-io/honeybadger-python/issues/262)) ([bd7caa0](https://github.com/honeybadger-io/honeybadger-python/commit/bd7caa07d8b4fb1421046f88a119d6b99053bbd7))

## [1.2.2](https://github.com/honeybadger-io/honeybadger-python/compare/v1.2.1...v1.2.2) (2026-04-16)


### Bug Fixes

* pass exc_traceback through exception_hook to payload ([#257](https://github.com/honeybadger-io/honeybadger-python/issues/257)) ([188ec2e](https://github.com/honeybadger-io/honeybadger-python/commit/188ec2e87b73eefe327a0f3892192cd31111f5a1))

## [1.2.1](https://github.com/honeybadger-io/honeybadger-python/compare/v1.2.0...v1.2.1) (2026-04-07)


### Bug Fixes

* connect django DBHoneybadger in celery worker ([#241](https://github.com/honeybadger-io/honeybadger-python/issues/241)) ([78a59f9](https://github.com/honeybadger-io/honeybadger-python/commit/78a59f9625b4c0e67a9132a9e223cc54567a710b))

## [1.2.0](https://github.com/honeybadger-io/honeybadger-python/compare/v1.1.3...v1.2.0) (2026-03-11)


### Features

* add convenience properties to Notice for before_notify callbacks ([#247](https://github.com/honeybadger-io/honeybadger-python/issues/247)) ([32bd1c2](https://github.com/honeybadger-io/honeybadger-python/commit/32bd1c2b1006d30ffcfbeb7cff0a96f608ab4a4c))


### Bug Fixes

* ensure celery prefork workers send manual `event()`s regardless of Insights ([#240](https://github.com/honeybadger-io/honeybadger-python/issues/240)) ([0633997](https://github.com/honeybadger-io/honeybadger-python/commit/06339974722c8b320228f367ed52528eca24a797))

## [1.1.3](https://github.com/honeybadger-io/honeybadger-python/compare/v1.1.2...v1.1.3) (2026-03-05)


### Bug Fixes

* auto-set force_sync=True in AWS Lambda ([#243](https://github.com/honeybadger-io/honeybadger-python/issues/243)) ([9dfd97f](https://github.com/honeybadger-io/honeybadger-python/commit/9dfd97fb055afef38834b11d5c5b088c04c8aee9))

## [1.1.2](https://github.com/honeybadger-io/honeybadger-python/compare/v1.1.1...v1.1.2) (2026-02-18)


### Bug Fixes

* use time.monotonic() for duration measurements ([#236](https://github.com/honeybadger-io/honeybadger-python/issues/236)) ([cae556f](https://github.com/honeybadger-io/honeybadger-python/commit/cae556f6fa538b8c8a22fbb038b2fa14dafdae51)), closes [#235](https://github.com/honeybadger-io/honeybadger-python/issues/235)

## [1.1.1](https://github.com/honeybadger-io/honeybadger-python/compare/v1.1.0...v1.1.1) (2026-01-30)


### Bug Fixes

* return notice id from notify ([#232](https://github.com/honeybadger-io/honeybadger-python/issues/232)) ([a74ed0a](https://github.com/honeybadger-io/honeybadger-python/commit/a74ed0aa32e8878735292761dd348b0a963f48e7)), closes [#231](https://github.com/honeybadger-io/honeybadger-python/issues/231)

## [1.1.0] - 2025-10-07
- Add Insights automatic instrumentation (#215)

## [1.0.3] - 2025-07-21
- Fix: Register signal handler only in main thread

## [1.0.2] - 2025-07-04
- Fix: Removes deprecated usage of datetime.utcnow

## [1.0.1] - 2025-06-09
- Fix: Always create error dictionary if exception is not provided (#222)

## [1.0.0] - 2025-06-05
- Allow overriding development environments (#218)

## [0.23.1] - 2025-05-23
- Fix: removes raising an exception in the `Notice` class.
- Fix: `fake_connection` returns same type as `connection` (#212)

## [0.23.0] - 2025-05-12
- Add `before_notify` hook to allow modification of notice before sending (#203)
- Allow tags to be passed explicitly (#202)
- Add `EventsWorker` for batching Insights events (#201)
- Breaking: raises an exception if neither an `exception` nor an `error_class` is passed to `honeybadger.notify()`

## [0.22.1] - 2025-04-22
- Fix: Prevent infinite loop in exception cause chains by capping traversal

## [0.22.0] - 2025-03-31
- Fix: `event_type` is not a required key for honeybadger.event()
- Docs: Update README to include honeybadger.event() usage

## [0.21] - 2025-02-11
- Fix: Merge (rather than replace) context from Celery task into report data (#189)

## [0.20.3] - 2025-01-23
- Fix: Only send a restricted set of environment variables

## [0.20.2] - 2024-08-04
- Django: Fix for automatically capturing user id and user name when available

## [0.20.1] - 2024-06-14
- Fix: Resolve "can't pickle '_io.TextIOWrapper' object" error (#173)

## [0.20.0] - 2024-06-01
- Feat: honeybadger.event() for sending events to Honeybadger Insights

## [0.19.1] - 2024-04-07

## [0.19.1] - 2024-04-07
- Fix: Ignore tuple keys when JSON-encoding dictionaries

## [0.19.0] - 2024-01-13
- AWS Lambda: Support for Python 3.9+

## [0.18.0] - 2024-01-12
- Flask: Support for Flask v3

## [0.17.0] - 2023-07-27
- Django: Automatically capture user id and user name when available

## [0.16.0] - 2023-07-12
- Django example actually generates an alert
- Target Django v4 in CI but not with Python v3.7
- Added Django v3.2 and v4.2 in version matrix for tests

## [0.15.2] - 2023-03-31
- honeybadger.notify() now returns notice uuid (#139)

## [0.15.1] - 2023-02-15

## [0.15.0] - 2023-02-01

## [0.14.1] - 2022-12-14

## [0.14.0] - 2022-12-10
### Added
- Add Celery integration. (#124)

## [0.13.0] - 2022-11-11

## [0.12.0] - 2022-10-04

## [0.11.0] - 2022-09-23
### Fixed
- Make fingerprint a top-level function parameter (#115)

## [0.10.0] - 2022-09-09
### Added
- Allow passing fingerprint in `notify()` (#115)

## [0.9.0] - 2022-08-18
### Added
- Recursively add nested exceptions to exception 'causes'

## [0.8.0] - 2021-11-01
### Added
- Added `excluded_exceptions` config option (#98)

## [0.7.1] - 2021-09-13
### Fixed
- Fixed post-python3.7 lambda bug: (#95, #97)
  > Lambda function not wrapped by honeybadger: module 'main' has no attribute 'handle_http_request'

## [0.7.0] - 2021-08-16
### Added
- Added log handler (#82)

### Fixed
- Allow 'None' as argument for context (#92)

## [0.6.0] - 2021-05-24
### Added
- Add new ASGI middleware plugin (FastAPI, Starlette, Uvicorn). (#84)
- Add FastAPI custom route. (#84)

### Fixed
- Fix deprecated `logger.warn` call. (#84)

## [0.5.0] - 2021-03-17

### Added
- Add `CSRF_COOKIE` to default filter_params (#44)
- Add `HTTP_COOKIE` to payload for flask & django (#44)
- Filter meta (cgi_data) attributes for flask & django (#43)
- Add `force_sync` config option (#60)
- Add additional server payload for AWS lambda environment (#60)

## [0.4.2] - 2021-02-04
### Fixed
- Fix wrong getattr statement (#65)

## [0.4.1] - 2021-01-19
### Fixed
- Make psutil optional for use in serverless environments (#63, @kstevens715)

## [0.4.0] - 2020-09-28
### Added
- Add support for filtering nested params (#58)

## [0.3.1] - 2020-09-01
### Fixed
- Release for Python 3.8

## [0.3.0] - 2020-06-02
### Added
- Add source snippets to backtrace lines (#50)

### Fixed
- Fix "AttributeError: module 'os' has no attribute 'getloadavg'" error on
  Windows (#53)
- Fix snippet offset bug (#54)

## [0.2.1] - 2020-01-13
- Fix context for threads (#41, @dstuebe)

## [0.2.0] - 2018-07-18
### Added
- Added Plugin system so users can extend the Honeybadger library to any framework (thanks @ifoukarakis!)
- Added Flask support (@ifoukarakis)
### Changed
- Moved DjangoHoneybadgerMiddleware to contrib.django and added DeprecationWarning at old import path

## [0.1.2] - 2018-01-16
### Fixed
- Fixed issue with exception reporting failing when stacktrace includes a non-file source path (eg. Cython extension)

## [0.1.1] - 2017-12-08
### Changed
- Changed how thread local variables are handled in order to fix issues with threads losing honeybadger config data

## [0.1.0] - 2017-11-03
### Added
- Block calls to honeybadger server when development like environment unless
  explicitly forced.

### Changed
- Remove unused `trace_threshold` config option.

## [0.0.6] - 2017-03-27
### Fixed
- Added support for Django 1.10 middleware changes.

## [0.0.5] - 2016-10-11
### Fixed
- Python 3 setup.py bug.

## [0.0.4] - 2016-10-11
### Fixed
- setup.py version importing bug.

## [0.0.3] - 2016-10-11
### Fixed
- Python 3 bug in `utils.filter_dict` - vineesha

## [0.0.2][0.0.2]
### Fixed
- Add Python 3 compatibility. -@demsullivan
- Convert exception to error message using `str()` (#13) -@krzysztofwos
