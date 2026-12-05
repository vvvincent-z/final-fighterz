# CourseBridge dependency attribution

CourseBridge is this project's display name for its course connection layer.
The external dependency keeps its original attribution and license below.

The original code in this repository is MIT licensed. It calls the download
and authentication modules of [jiujiastudy](https://github.com/jiujiastudy/jiujiastudy)
as a separate dependency. The upstream project is not relicensed by this repository.

- Pinned revision: `e4473a02d2c32719b1e9de792a31dcce0923a563`.
- Upstream license: [PolyForm Noncommercial 1.0.0](https://github.com/jiujiastudy/jiujiastudy/blob/e4473a02d2c32719b1e9de792a31dcce0923a563/LICENSE).
- Required Notice: Copyright 悉尼苏丹 (https://github.com/jiujiastudy/jiujiastudy)

Bootstrap verifies the archive hash from `backend.lock.json` and retains the
upstream license and notices in an independent local cache. It does not
register or invoke the upstream study-planning skill. Only connection,
authentication, course discovery and read-only material download are used.

The upstream noncommercial terms still apply to that dependency. MIT licensing
of our own code does not grant commercial rights to the upstream dependency.
Existing user installations may have other revisions and must retain their
own notices. No university materials, credentials or login sessions are
included in this repository. The demo course is written for this project.
