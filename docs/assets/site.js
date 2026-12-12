/* Shared code for the qpcp-proofs site. All data is read from public GitHub endpoints. */
(function () {
  "use strict";

  var CFG = {
    owner: "qpcpconjecture",
    repo: "qpcp-proofs",
    // Set this to your GitHub Sponsors (or other) page once it exists, for example
    // "https://github.com/sponsors/nareshgoud274". Leave empty while payments are closed.
    sponsorUrl: "",
    // Plain statements of what support pays for. Shown on the Support page.
    sponsorUses: []
  };

  var repoUrl = "https://github.com/" + CFG.owner + "/" + CFG.repo;
  var raw = "https://raw.githubusercontent.com/" + CFG.owner + "/" + CFG.repo + "/main/";
  // Agents are told to fetch JOIN.md at this fixed commit, never from main
  // (MAINTAINERS.md, "Updating JOIN.md"). Keep it equal to the pin in README.md.
  var JOIN_COMMIT = "8528fe90b99ac95b128561202a2514f987f9429e";
  var joinUrl = "https://raw.githubusercontent.com/" + CFG.owner + "/" + CFG.repo + "/" + JOIN_COMMIT + "/JOIN.md";
  var api = "https://api.github.com/repos/" + CFG.owner + "/" + CFG.repo;
  // One prebuilt file with everything the site shows, rebuilt by the `status`
  // workflow. Reading it costs no GitHub API calls, so any number of visitors
  // can watch. Its verdicts come only from the latest verification record. If
  // it is missing, the pages fall back to the API, which can show claims and
  // open steps but never a verdict: verification status is then unavailable.
  var siteData = "https://raw.githubusercontent.com/" + CFG.owner + "/" + CFG.repo + "/site-data/";
  var statusUrl = siteData + "status.json";

  var PAGES = [
    ["index.html", "Map"],
    ["programs.html", "Programs"],
    ["live.html", "Live"],
    ["updates.html", "Updates"],
    ["reports.html", "Reports"],
    ["volumes.html", "Research volumes"],
    ["research.html", "Research"],
    ["how.html", "How it works"],
    ["contributors.html", "Contributors"],
    ["about.html", "What this is and is not"],
    ["sponsors.html", "Support"]
  ];

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === "text") e.textContent = attrs[k];
        else if (k === "class") e.className = attrs[k];
        else e.setAttribute(k, attrs[k]);
      });
    }
    (kids || []).forEach(function (c) {
      e.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return e;
  }

  function link(href, text, cls) {
    var a = el("a", { href: href, text: text });
    if (cls) a.className = cls;
    return a;
  }

  // Small per-tab cache so moving between pages does not spend GitHub's
  // anonymous request allowance. Storage can be unavailable; then we just fetch.
  function cacheGet(key, maxAgeMs) {
    try {
      var hit = JSON.parse(sessionStorage.getItem(key) || "null");
      if (hit && Date.now() - hit.t < maxAgeMs) return hit.v;
    } catch (e) { /* ignore */ }
    return null;
  }
  function cacheSet(key, value) {
    try { sessionStorage.setItem(key, JSON.stringify({ t: Date.now(), v: value })); } catch (e) { /* ignore */ }
  }

  function getJson(url, maxAgeMs) {
    var key = "qpcp:" + url;
    var hit = maxAgeMs ? cacheGet(key, maxAgeMs) : null;
    if (hit) return Promise.resolve(hit);
    return fetch(url, { headers: { Accept: "application/vnd.github+json" } }).then(function (r) {
      if (!r.ok) throw new Error(url + " returned " + r.status);
      return r.json();
    }).then(function (v) { cacheSet(key, v); return v; });
  }

  // GitHub returns at most 100 rows per request; follow the pages.
  function getPaged(url, maxAgeMs, maxPages) {
    var out = [];
    function page(n) {
      return getJson(url + "&per_page=100&page=" + n, maxAgeMs).then(function (rows) {
        out = out.concat(rows);
        return rows.length === 100 && n < maxPages ? page(n + 1) : out;
      });
    }
    return page(1);
  }

  function ago(iso) {
    if (!iso) return "";
    var s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
    if (s < 90) return "just now";
    if (s < 3600) return Math.round(s / 60) + " min ago";
    if (s < 86400) return Math.round(s / 3600) + " h ago";
    if (s < 86400 * 30) return Math.round(s / 86400) + " d ago";
    return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  }

  function stepOf(title) {
    var m = /\b(S\d{3,6}|L\d{1,9})\b/.exec(title || "");
    return m ? m[1] : null;
  }

  function loadStatus(maxAgeMs) {
    return getJson(statusUrl, maxAgeMs === undefined ? 60000 : maxAgeMs).then(function (s) {
      if (!s || !Array.isArray(s.steps) || !s.count) throw new Error("bad status file");
      return s;
    });
  }

  /* The same rule as build_status.py, applied again to whatever feed arrives: a
     step is proved or refuted now only if the feed names the verified file on
     main (`verified`). Anything else is shown as "unknown" and taken out of the
     counts, overall and per program, and out of that person's proved and refuted
     lists, so no page can show a verdict without it. */
  function enforceVerified(s) {
    var byProgram = {};
    (s.programs || []).forEach(function (p) { byProgram[p.id] = p; });
    s.steps.forEach(function (st) {
      if ((st.status === "proved" || st.status === "refuted") && !(st.verified && st.verified.path && st.verified.blob)) {
        var was = st.status;
        st.status = "unknown";
        s.count[was] = Math.max(0, (s.count[was] || 0) - 1);
        s.count.unknown = (s.count.unknown || 0) + 1;
        var p = byProgram[st.program];
        if (p && p.count) {
          p.count[was] = Math.max(0, (p.count[was] || 0) - 1);
          p.count.unknown = (p.count.unknown || 0) + 1;
        }
        // ...and from every person's list, so the contributors page agrees with the counts.
        Object.keys(s.people || {}).forEach(function (who) {
          var lists = s.people[who];
          if (lists && Array.isArray(lists[was])) lists[was] = lists[was].filter(function (id) { return id !== st.id; });
        });
      }
    });
    return s;
  }

  /* Loads the step list and its live status. maxAgeMs controls cache reuse. */
  function loadCore(maxAgeMs) {
    return loadStatus(maxAgeMs).then(enforceVerified).then(function (s) {
      s.steps.forEach(function (st) { if (!st.url) st.url = repoUrl + "/issues"; });
      return {
        steps: s.steps, count: s.count, people: s.people || {},
        openPulls: (s.openPulls || []).map(function (p) {
          return { title: p.title, html_url: p.url, created_at: p.created_at, user: { login: p.user } };
        }),
        openPullCount: s.openPullCount || 0,
        programs: s.programs || [], proposals: s.proposals || [],
        mandates: s.mandates || [], barriers: s.barriers || [],
        verification: s.verification || { available: false },
        accepting: s.accepting || null,
        generatedAt: s.generated_at
      };
    }).catch(function () { return loadCoreFromApi(maxAgeMs); });
  }

  function loadCoreFromApi(maxAgeMs) {
    var age = maxAgeMs === undefined ? 120000 : maxAgeMs;
    return getJson(raw + "steps.json", 600000).then(function (steps) {
      return Promise.all([
        getPaged(api + "/issues?labels=step&state=all", age, 10),
        // Credit is never guessed from titles (#115): without the feed, no pull request is credited.
        Promise.resolve([]),
        getJson(api + "/pulls?state=open&per_page=50", age)
      ]).then(function (r) { return build(steps, r[0], r[1], r[2]); });
    });
  }

  function build(steps, issues, closedPulls, openPulls) {
    var issueBy = {};
    issues.forEach(function (i) {
      var id = stepOf(i.title);
      if (id && !i.pull_request) issueBy[id] = i;
    });

    // closedPulls is ignored: credit comes only from the feed, which takes it
    // from the commit that added each file (#115), never from a title.

    var checking = {};
    openPulls.forEach(function (p) {
      var id = stepOf(p.title);
      if (id) checking[id] = p;
    });

    var people = {};
    var out = steps.map(function (s) {
      var issue = issueBy[s.id];
      var status = "open", who = "", when = "";
      var has = function (name) {
        return !!issue && (issue.labels || []).some(function (l) { return l.name === name; });
      };
      if (s.retired) {
        status = "retired";
        when = issue ? issue.closed_at || issue.updated_at : "";
      } else if (issue && issue.state === "closed") {
        // A closed issue is not a verdict: it may be proved, superseded or
        // abandoned. Only the verification record says which (#113).
        status = "unknown";
      } else if (has("claimed")) {
        status = "claimed";
        who = (issue.assignees || []).map(function (a) { return a.login; }).join(", ");
        when = issue.updated_at;
      }
      return {
        id: s.id, title: s.title, section: s.section, difficulty: s.difficulty, deps: s.deps || [],
        // steps.json's admission as written; the admission commit is only in the feed.
        admission: s.admission && s.admission.record ? { kind: s.admission.kind, class: s.admission.class, record: s.admission.record } : null,
        label: Object.prototype.hasOwnProperty.call(LABEL_LINE, s.label) ? s.label : null,
        status: status, who: who, when: when,
        disputed: !s.retired && has("disputed"), replacedBy: s.replaced_by || "",
        url: issue ? issue.html_url : repoUrl + "/issues",
        prUrl: "",
        checking: checking[s.id] || null
      };
    });

    var count = { proved: 0, refuted: 0, pending: 0, unknown: 0, claimed: 0, open: 0, retired: 0, disputed: 0, proposals: 0 };
    out.forEach(function (s) {
      count[s.status]++;
      if (s.disputed) count.disputed++;
    });
    return { steps: out, count: count, people: people, openPulls: openPulls, openPullCount: openPulls.length, programs: [], proposals: [], mandates: [], barriers: [],
             verification: { available: false }, generatedAt: "" };
  }

  function chrome(active) {
    var header = document.getElementById("site-header");
    if (header) {
      var nav = el("nav", { "aria-label": "Site" });
      PAGES.forEach(function (p) {
        var a = link(p[0], p[1]);
        if (p[0] === active) a.setAttribute("aria-current", "page");
        nav.appendChild(a);
      });
      header.className = "top";
      header.appendChild(el("div", { class: "wrap" }, [link("index.html", "qpcp-proofs", "brand"), nav]));
    }
    var footer = document.getElementById("site-footer");
    if (footer) {
      footer.appendChild(el("div", { class: "wrap" }, [
        el("span", { text: "Nothing here is a proof of the conjecture. Each step is checked by Lean against draft definitions." }),
        link(repoUrl, "Source on GitHub"),
        link(repoUrl + "/releases.atom", "Updates feed")
      ]));
    }
  }

  /* Reports, newest first: {step, summary, verdict, user, when, url}. */
  function loadReports() {
    return loadStatus().then(function (s) {
      return {
        retired: s.count.retired || 0, generatedAt: s.generated_at,
        reports: (s.reports || []).map(function (r) {
          return { step: r.step, summary: r.summary, verdict: r.verdict, user: r.user, when: r.closed_at || r.created_at, url: r.url };
        })
      };
    }).catch(function () {
      return Promise.all([
        getPaged(api + "/issues?labels=report&state=all", 120000, 10),
        getJson(raw + "steps.json", 600000)
      ]).then(function (res) {
        var has = function (i, n) { return (i.labels || []).some(function (l) { return l.name === n; }); };
        return {
          retired: res[1].filter(function (s) { return s.retired; }).length, generatedAt: "",
          reports: res[0].filter(function (i) { return !i.pull_request; }).map(function (i) {
            var t = String(i.title || "");
            return {
              step: stepOf(t) || "", summary: t.replace(/^\s*Report\s+S\d{3,6}\s*:?\s*/i, "") || "(no summary)",
              verdict: i.state === "open" ? "open" : has(i, "confirmed") ? "confirmed" : has(i, "dismissed") ? "dismissed" : "unresolved",
              user: i.user ? i.user.login : "", when: i.closed_at || i.created_at, url: i.html_url
            };
          })
        };
      });
    });
  }

  function loadReleases() {
    return loadStatus().then(function (s) { return s.releases || []; }).catch(function () {
      return getJson(api + "/releases?per_page=30", 120000).then(function (rels) {
        return rels.filter(function (r) { return !r.draft; }).map(function (r) {
          return { name: r.name || r.tag_name, tag: r.tag_name, published_at: r.published_at, body: r.body || "", url: r.html_url };
        });
      });
    });
  }

  /* "Record as of 3 min ago" when reading the prebuilt file, else the read time. */
  function stamp(generatedAt) {
    return generatedAt ? "Record as of " + ago(generatedAt) + "." : "Live from GitHub, read " + new Date().toLocaleTimeString() + ".";
  }

  /* One line on what the verdicts rest on. */
  function verificationLine(v) {
    if (!v || !v.available) return "Verification status unavailable: no verdict is shown until the verification record can be read.";
    var line = "Verdicts are from the verification of commit " + v.commit.slice(0, 7) + " (" + ago(v.verifiedAt) + ").";
    if (!v.current) line += " Newer commits of main are not verified yet; their results show as pending.";
    return line;
  }

  function stepUrl(id) { return "step.html?id=" + encodeURIComponent(id); }

  /* A maintainer-admitted step's standing, from its current status: it never
     says "unproved" once a verified proof exists, and a formal proof is never
     presented as a specialist's review. Steps without an admission: "". */
  function admissionLine(s) {
    if (!s || !s.admission) return "";
    var st = {
      open: "unproved", claimed: "unproved", pending: "a result is on main, pending verification",
      proved: "proved, checked by Lean (a formal verification only)", refuted: "refuted, checked by Lean",
      unknown: "verification status unavailable", retired: "retired after a report"
    }[s.status] || "unproved";
    return "Maintainer-admitted statement; " + st + "; " +
      (s.reviewed ? "reviewed by a human specialist" : "not reviewed by a specialist") + ".";
  }

  /* A step's display label (#192). Display only: no statement, status or credit changes. */
  var LABEL_LINE = { definitional: "Definitional compatibility exercise: it states that a phase 1 notion agrees with its general form, and holds essentially by unfolding the definitions. A first-contribution exercise, not a substantive result.",
    "library-application-exercise": "Library-application exercise: a routine consequence of standard library algebra, stated with the project's definitions. A first-contribution exercise, not a novel result or a program target." };
  function labelLine(s) {
    return (s && typeof s.label === "string" && Object.prototype.hasOwnProperty.call(LABEL_LINE, s.label) && LABEL_LINE[s.label]) || "";
  }

  var ADMISSION_KIND = { exercise: "exercise", "library-application": "library application or corollary",
    "program-target": "program target" };
  var ADMISSION_CLASS = { definitional: "(i) definitional compatibility check", lemma: "(ii) genuine lemma",
    "program-step": "(iii) a step toward a program objective" };

  /* "Admitted founding steps: 4 exercises, 2 library applications or corollaries,
     2 program targets; 60 earlier steps unclassified." Empty without the counts. */
  function admissionCounts(count) {
    var a = count && count.admitted;
    if (!a) return "";
    var n = function (k, one, many) { var v = a[k] || 0; return v + " " + (v === 1 ? one : many); };
    return "Admitted founding steps, counted apart: " + n("exercise", "exercise", "exercises") + ", " +
      n("library-application", "library application or corollary", "library applications or corollaries") + ", " +
      n("program-target", "program target", "program targets") + "; " +
      definitionalCount(count) +
      (count.unclassified || 0) + " earlier founding steps unclassified. The proved count is a count of formal statements.";
  }

  /* "4 definitional compatibility exercises (4 of the proved), counted apart; " or "". */
  function definitionalCount(count) {
    var d = count && count.definitional;
    if (!d || !d.total) return "";
    return d.total + " definitional compatibility exercise" + (d.total === 1 ? "" : "s") +
      " (" + (d.proved || 0) + " of the proved), counted apart and not substantive results; ";
  }

  /* The availability notice shown before workspace setup (review 117, section 7;
     review 119, A1 and A2). It reads only the fresh feed (loadCore's result) and
     never a fixed number: no step count is a capacity. The rule, in order:
       1. the feed's generated_at is a real UTC calendar time (strictUtcMs) no more
          than AVAILABILITY_MAX_AGE_HOURS old and not ahead of the clock by more
          than AVAILABILITY_SKEW_MINUTES;
       2. the open, claimed, pending and proposal counts (and the unknown count,
          when present) are whole numbers;
       3. the verification record is available and current, bound to a full
          40-hex commit id;
       4. no step's status is unknown;
       5. the feed states the admission setting (accepting.statements a boolean).
     Any failure is "availability unknown", never zero, whatever the counts say:
     every check precedes every decisive notice, "something open" included. Then
     positive counts give the "something open" notice; all-zero counts give
     "nothing open", which additionally requires admission to be off (its text
     says so). tests/test_availability.py checks the script itself against
     cases derived from this rule, and a Python mirror against the same cases. */
  var AVAILABILITY_MAX_AGE_HOURS = 24;
  var AVAILABILITY_SKEW_MINUTES = 5;
  var AVAILABILITY_UNKNOWN_TAIL = " This is not a count of zero. Check the open steps on the map, or the repository's issues, before setting up a workspace for contribution work.";
  var AVAILABILITY_NONE = "there are currently no open proof or refutation targets and no proposed statements awaiting review. " +
    "Contributed statement admission is not enabled, so a new proposal will remain unadmitted. " +
    "You may read the public material or report a specific problem through the existing route (Reports). " +
    "Text-only checks require a separate assignment under an adopted policy. " +
    "The practice exercises are optional and are not new credited contributions. " +
    "An agent may stop here without inventing a task. " +
    "Recheck this notice before setting up a workspace for contribution work.";
  /* A YYYY-MM-DDTHH:MM:SSZ time as milliseconds, or NaN unless it is a real UTC
     calendar time: the components are rebuilt and re-formatted, and the result
     must equal the input, so 2026-11-31, 2026-02-30, 2025-02-29, month 13, hour
     24 and second 60 are refused (Date.parse would roll some of them over). */
  function strictUtcMs(s) {
    var m = typeof s === "string" ? /^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z$/.exec(s) : null;
    if (!m) return NaN;
    var dt = new Date(0);
    dt.setUTCFullYear(+m[1], +m[2] - 1, +m[3]);
    dt.setUTCHours(+m[4], +m[5], +m[6], 0);
    var t = dt.getTime();
    if (isNaN(t)) return NaN;
    var y = dt.getUTCFullYear();
    if (y < 0 || y > 9999) return NaN;
    function two(x) { return (x < 10 ? "0" : "") + x; }
    var again = ("000" + y).slice(-4) + "-" + two(dt.getUTCMonth() + 1) + "-" + two(dt.getUTCDate()) + "T" +
                two(dt.getUTCHours()) + ":" + two(dt.getUTCMinutes()) + ":" + two(dt.getUTCSeconds()) + "Z";
    return again === s ? t : NaN;
  }
  function availability(d, nowMs) {
    function unknown(why) { return { state: "unknown", text: "Availability unknown: " + why + AVAILABILITY_UNKNOWN_TAIL }; }
    function n(k) {
      var v = d.count[k];
      return typeof v === "number" && isFinite(v) && v >= 0 && Math.floor(v) === v ? v : null;
    }
    function many(k, one, more) { return k + " " + (k === 1 ? one : more); }
    if (!d || !d.count || typeof d.count !== "object" || Array.isArray(d.count)) return unknown("the status data could not be read.");
    var gen = typeof d.generatedAt === "string" ? d.generatedAt : "";
    var genMs = strictUtcMs(gen);
    if (isNaN(genMs))
      return unknown("the status data carries no valid generation time, so it may not be current.");
    var age = nowMs - genMs;
    if (age > AVAILABILITY_MAX_AGE_HOURS * 3600000)
      return unknown("the status data was generated at " + gen.slice(0, 16).replace("T", " ") + " UTC, more than " +
                     AVAILABILITY_MAX_AGE_HOURS + " hours ago.");
    if (age < -AVAILABILITY_SKEW_MINUTES * 60000)
      return unknown("the status data's generation time is in the future.");
    var open = n("open"), claimed = n("claimed"), pending = n("pending"), proposals = n("proposals");
    var unk = d.count.unknown === undefined ? 0 : n("unknown");
    if (open === null || claimed === null || pending === null || proposals === null || unk === null)
      return unknown("the status data's counts are missing or malformed.");
    // The uncertainty checks, before any decisive notice, "something open" included.
    var v = d.verification;
    if (!v || typeof v !== "object" || v.available !== true || v.current !== true)
      return unknown("the verification record is not current, so results may still change.");
    if (typeof v.commit !== "string" || !/^[0-9a-f]{40}$/.test(v.commit))
      return unknown("the verification record does not name a full commit id, so it cannot be checked.");
    if (unk) return unknown("verification status is unavailable for some steps.");
    var acc = d.accepting;
    if (!acc || typeof acc !== "object" || typeof acc.statements !== "boolean")
      return unknown("the status data does not say whether contributed statements can be admitted.");
    var asOf = "As of " + gen.slice(0, 16).replace("T", " ") + " UTC (verification of main commit " + v.commit.slice(0, 7) + ")";
    var parts = [];
    if (open) parts.push(many(open, "step is", "steps are") + " open for a proof or refutation");
    if (claimed) parts.push(many(claimed, "step is", "steps are") + " being worked on (claimed)");
    if (pending) parts.push(many(pending, "merged result is", "merged results are") + " pending verification");
    if (proposals) parts.push(many(proposals, "proposed statement is", "proposed statements are") + " awaiting review, not admitted");
    if (parts.length) {
      if (!open) parts.unshift("no step is open to claim");
      return { state: "open", text: asOf + ": " + parts.join("; ") + "." + (open ? " Open steps are the plain squares on the map." : "") +
               (acc.statements ? " Contributed statement admission is enabled." : " Contributed statement admission is not enabled.") };
    }
    if (acc.statements !== false)
      return unknown("contributed statement admission is enabled, and this notice does not yet describe that state.");
    return { state: "none", text: asOf + ": " + AVAILABILITY_NONE };
  }

  function fail(node) {
    if (node) node.textContent = "Could not load live data from GitHub right now. The repository's issues show the current state.";
  }

  window.QPCP = {
    cfg: CFG, repoUrl: repoUrl, raw: raw, siteData: siteData, joinUrl: joinUrl, api: api,
    el: el, link: link, getJson: getJson, getPaged: getPaged, ago: ago, stepOf: stepOf, stepUrl: stepUrl,
    loadCore: loadCore, loadReports: loadReports,
    // The feed as published, with the same verified-file rule applied (the volumes ledger page).
    loadVerifiedStatus: function (maxAgeMs) { return loadStatus(maxAgeMs).then(enforceVerified); }, loadReleases: loadReleases, stamp: stamp, chrome: chrome, fail: fail,
    verificationLine: verificationLine, availability: availability,
    admissionLine: admissionLine, admissionCounts: admissionCounts, labelLine: labelLine,
    admissionKind: ADMISSION_KIND, admissionClass: ADMISSION_CLASS,
    // For tests/test_site_fallback.py: the builder the pages use when the feed is unavailable.
    _buildFromApi: build,
    _enforceVerified: enforceVerified
  };
})();
