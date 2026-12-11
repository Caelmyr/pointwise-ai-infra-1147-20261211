#!/usr/bin/env bash
# LanternDesk GSB 1147 reproducible comparison walkthrough.
#
# Runs the full trial -> plan -> expose -> pickup -> read-image chain for the
# two independent work orders built from examples/coarse.json paired with
# examples/near-strong.json / examples/near-uncertain.json, then exercises the
# one-artifact rule, the receiving-window refusal, the normal/slow-start
# pickup contrast and the cross-process shift handover cases.
#
# Usage:
#   bash scripts/gsb_walkthrough.sh
#   LANTERNDESK_RUN_DIR=/tmp/gsb-run LANTERNDESK_HTTP_PORT=23399 \
#       bash scripts/gsb_walkthrough.sh
#
# The script only needs Python 3.11 with the standard library and bash.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EX="$ROOT/examples"
RUN_DIR="${LANTERNDESK_RUN_DIR:-$(mktemp -d /tmp/lanterndesk-gsb.XXXXXX)}"
HTTP_PORT="${LANTERNDESK_HTTP_PORT:-23399}"
DB="$RUN_DIR/lantern.sqlite"
export PYTHONPATH="$ROOT/src"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$RUN_DIR"

PASS=0
ok() { PASS=$((PASS + 1)); echo "  ok  $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

# Run a LanternDesk CLI command; stdout is the JSON document.
ld() { python3 -m lanterndesk --db "$DB" "$@"; }

# Extract a dotted field from JSON on stdin (list indices are numeric parts).
# Missing keys print the literal "null" instead of failing the pipeline.
jget() {
  python3 -c 'import json,sys
path=sys.argv[1].split(".")
d=json.load(sys.stdin)
try:
    for part in path:
        d = d[int(part)] if part.isdigit() else d[part]
except (KeyError, IndexError, TypeError):
    print("null"); raise SystemExit(0)
if isinstance(d, str): print(d)
elif isinstance(d, bool): print("true" if d else "false")
elif d is None: print("null")
else: print(json.dumps(d, sort_keys=True, separators=(",", ":")))' "$1"
}

# Print an optional nested action count (Python None -> "None").
action_count() {
  python3 -c 'import json,sys; print(json.load(sys.stdin)["actions"].get(sys.argv[1]))' "$1"
}

assert_eq() {
  local got="$1" want="$2" label="$3"
  if [ "$got" != "$want" ]; then
    fail "$label: got [$got], want [$want]"
  fi
  ok "$label = $got"
}

assert_json() { # assert_json <json-text> <dotted-path> <expected> <label>
  local text="$1" path="$2" want="$3" label="$4" got
  got="$(printf '%s' "$text" | jget "$path")"
  assert_eq "$got" "$want" "$label"
}

# Expect a business refusal (CLI exit 2) whose stderr matches a regex.
expect_reject() {
  local pattern="$1"; shift
  local out="$RUN_DIR/.last-out" err="$RUN_DIR/.last-err"
  if "$@" >"$out" 2>"$err"; then
    fail "expected refusal matching /$pattern/: $* (stdout: $(cat "$out"))"
  fi
  grep -Eq "$pattern" "$err" || fail "error for [$*] does not match /$pattern/: $(cat "$err")"
  ok "refused as expected: $* -> $(cat "$err")"
}

open_pair() { # open_pair <film> <near-file>
  ld open "$1" "$EX/strip.json" >/dev/null
  ld feed "$1" "$EX/coarse.json" >/dev/null
  ld feed "$1" "$EX/$2" >/dev/null
}

echo "== LanternDesk GSB walkthrough =="
echo "root=$ROOT"
echo "run_dir=$RUN_DIR  db=$DB"

# ---------------------------------------------------------------------------
# Step 0: the prescribed normal rehearsal (self-contained strong evidence).
# ---------------------------------------------------------------------------
echo "-- step 0: PYTHONPATH=src python3 -m lanterndesk demo gsb-demo"
DEMO="$(ld demo gsb-demo)"
assert_json "$DEMO" "receipt.at" "7" "demo full receipt completes at grid 7"
assert_json "$DEMO" "receipt.format" "full" "demo format is full"
assert_json "$DEMO" "readback.pixels" "[12,220,18,30]" "demo retains four point pixels"
ok "demo chain (plan -> expose 5 at wake 2 -> pickup -> readback) green"

# ---------------------------------------------------------------------------
# Step 1: two independent work orders, same frozen denominator, rigorous
# interval-censored envelopes over ALL compatible reports.
# ---------------------------------------------------------------------------
echo "-- step 1: evidence contrast coarse+near-strong vs coarse+near-uncertain"
open_pair gsb-strong near-strong.json
open_pair gsb-weak near-uncertain.json

STRONG_3="$(ld forecast gsb-strong 3)"
assert_json "$STRONG_3" "certain" "3" "strong @cutoff 3 guaranteed"
assert_json "$STRONG_3" "possible" "3" "strong @cutoff 3 maximum"
assert_json "$STRONG_3" "total" "4" "strong denominator stays 4"
assert_json "$STRONG_3" "eligible" "true" "strong full cutoff (due 8 - 5) assured at 3/4"
STRONG_5="$(ld forecast gsb-strong 5)"
assert_json "$STRONG_5" "certain" "3" "strong @cutoff 5 guaranteed"
assert_json "$STRONG_5" "possible" "4" "strong @cutoff 5 maximum (one bin straddles)"

WEAK_3="$(ld forecast gsb-weak 3)"
assert_json "$WEAK_3" "certain" "2" "weak @cutoff 3 guaranteed (only its cut-2 bin)"
assert_json "$WEAK_3" "possible" "3" "weak @cutoff 3 maximum (cut 3..4 mass may sit early)"
assert_json "$WEAK_3" "total" "4" "weak denominator stays 4"
assert_json "$WEAK_3" "eligible" "false" "weak full evidence is below 3/4"
WEAK_5="$(ld forecast gsb-weak 5)"
assert_json "$WEAK_5" "certain" "3" "weak @cutoff 5 guaranteed (preview cutoff)"
assert_json "$WEAK_5" "possible" "4" "weak @cutoff 5 maximum"
assert_json "$WEAK_5" "eligible" "true" "weak preview evidence reaches 3/4"

echo "-- step 1b: report order and synonymous cuts are equivalent"
# Swapped order on a fresh box: near report first, coarse second.
ld open gsb-order-swap "$EX/strip.json" >/dev/null
ld feed gsb-order-swap "$EX/near-strong.json" >/dev/null
ld feed gsb-order-swap "$EX/coarse.json" >/dev/null
assert_eq "$(ld forecast gsb-order-swap 3 | jget certain)" "3" "swapped order strong certain"
assert_eq "$(ld forecast gsb-order-swap 3 | jget possible)" "3" "swapped order strong possible"
assert_eq "$(ld forecast gsb-order-swap 3)" "$STRONG_3" "swapped order yields identical forecast document"

cat > "$RUN_DIR/syn-strong.json" <<'JSON'
{"lot":"deck-8","source":"check-syn","count":4,
 "bins":[{"upper":2,"count":3},{"upper":4,"count":0},{"upper":6,"count":1}]}
JSON
ld open gsb-syn-strong "$EX/strip.json" >/dev/null
ld feed gsb-syn-strong "$EX/coarse.json" >/dev/null
ld feed gsb-syn-strong "$EX/near-strong.json" >/dev/null
ld feed gsb-syn-strong "$RUN_DIR/syn-strong.json" >/dev/null
assert_eq "$(ld forecast gsb-syn-strong 3)" "$STRONG_3" "redundant zero cut at known cut 4 is equivalent (strong)"
assert_eq "$(ld forecast gsb-syn-strong 5 | jget possible)" "4" "synonymous cuts keep strong @5 envelope"

cat > "$RUN_DIR/syn-weak.json" <<'JSON'
{"lot":"deck-8","source":"check-syn-w","count":4,
 "bins":[{"upper":2,"count":2},{"upper":4,"count":1},{"upper":6,"count":1}]}
JSON
ld open gsb-syn-weak "$EX/strip.json" >/dev/null
ld feed gsb-syn-weak "$EX/coarse.json" >/dev/null
ld feed gsb-syn-weak "$EX/near-uncertain.json" >/dev/null
ld feed gsb-syn-weak "$RUN_DIR/syn-weak.json" >/dev/null
assert_eq "$(ld forecast gsb-syn-weak 3)" "$WEAK_3" "redundant shared cuts are equivalent (weak)"
assert_eq "$(ld forecast gsb-syn-weak 5)" "$WEAK_5" "synonymous cuts keep weak @5 envelope"

# ---------------------------------------------------------------------------
# Step 2: admission differences through the real plan entry.  The weak group
# cannot install full but can install (and actually deliver) preview.
# ---------------------------------------------------------------------------
echo "-- step 2: format admission differs between the two work orders"
STRONG_FULL_PLAN="$(ld plan gsb-strong --format full)"
assert_json "$STRONG_FULL_PLAN" "proof.certain" "3" "strong explicit full plan carries assured proof"
assert_json "$STRONG_FULL_PLAN" "proof.eligible" "true" "strong full plan admissible"
STRONG_PREV_PLAN="$(ld plan gsb-strong --format preview)"
assert_json "$STRONG_PREV_PLAN" "proof.cutoff" "5" "strong preview plan cutoff is due-3"

expect_reject "insufficient assured on-time evidence" ld plan gsb-weak --format full
expect_reject "insufficient assured on-time evidence" ld plan gsb-weak
WEAK_PREV_PLAN="$(ld plan gsb-weak --format preview)"
printf '%s\n' "$WEAK_PREV_PLAN" > "$RUN_DIR/gsb-weak-preview-plan.json"
assert_json "$WEAK_PREV_PLAN" "format" "preview" "weak group can adopt preview"
ld commit-plan gsb-weak "$RUN_DIR/gsb-weak-preview-plan.json" >/dev/null
ld wake gsb-weak 2 >/dev/null
ld expose gsb-weak 3 >/dev/null
WEAK_RECEIPT="$(ld pickup gsb-weak)"
printf '%s\n' "$WEAK_RECEIPT" > "$RUN_DIR/gsb-weak-preview-receipt.json"
assert_json "$WEAK_RECEIPT" "format" "preview" "weak cassette delivers preview"
assert_json "$WEAK_RECEIPT" "at" "5" "weak preview finishes at grid 5 (first review round)"
assert_json "$WEAK_RECEIPT" "width" "2" "weak preview has two averaged pixels"
assert_json "$WEAK_RECEIPT" "pgm" $'P2\n2 1\n255\n116 24' "weak preview PGM is pairwise integer averages"
WEAK_READ="$(ld read-image "$RUN_DIR/gsb-weak-preview-receipt.json")"
assert_json "$WEAK_READ" "pixels" "[116,24]" "weak read-image recovers real grays"
ok "evidence-weaker work order still runs 缩片 end to end"

# ---------------------------------------------------------------------------
# Step 3: near-strong daily default strategy = preview (routine first review
# at grid 5); full stays explicitly selectable for point detail at grid 7.
# The daily cassette registers exactly one artifact.
# ---------------------------------------------------------------------------
echo "-- step 3: near-strong daily default preview vs explicit full detail"
open_pair gsb-daily near-strong.json
DAILY_PLAN="$(ld plan gsb-daily --format preview)"
printf '%s\n' "$DAILY_PLAN" > "$RUN_DIR/gsb-daily-preview-plan.json"
ld commit-plan gsb-daily "$RUN_DIR/gsb-daily-preview-plan.json" >/dev/null
ld wake gsb-daily 2 >/dev/null          # 按样例第 2 格实测开灯
ld expose gsb-daily 3 >/dev/null       # 缩片 3 个亮灯格
DAILY_RECEIPT="$(ld pickup gsb-daily)"
printf '%s\n' "$DAILY_RECEIPT" > "$RUN_DIR/gsb-daily-preview-receipt.json"
assert_json "$DAILY_RECEIPT" "at" "5" "daily preview completes exactly at grid 5"
assert_json "$DAILY_RECEIPT" "pgm" $'P2\n2 1\n255\n116 24' "daily preview pixels [116,24] (averaged pairs)"
DAILY_READ="$(ld read-image "$RUN_DIR/gsb-daily-preview-receipt.json")"
assert_json "$DAILY_READ" "pixels" "[116,24]" "daily read-image pixels"
assert_json "$DAILY_READ" "tones.max_contrast" "92" "daily preview contrast is 116-24=92"
assert_eq "$(ld actions gsb-daily | jget actions.pickup)" "1" "receiving desk registered exactly one daily artifact"

# Original ticket is re-sent verbatim and reused (no second activation/event).
RESEND="$(ld commit-plan gsb-daily "$RUN_DIR/gsb-daily-preview-plan.json")"
assert_json "$RESEND" "format" "preview" "verbatim original plan ticket resend is reused"
assert_eq "$(ld actions gsb-daily | jget actions.commit-plan)" "1" "plan ticket commit recorded once"
# The same physical cassette cannot switch to full after the preview freeze.
DAILY_FULL_PLAN="$(ld plan gsb-daily --format full)"
printf '%s\n' "$DAILY_FULL_PLAN" > "$RUN_DIR/gsb-daily-full-plan.json"
expect_reject "already has a different plan" ld commit-plan gsb-daily "$RUN_DIR/gsb-daily-full-plan.json"
assert_eq "$(ld pickup gsb-daily | jget format)" "preview" "repeat pickup returns the sole preview receipt"
assert_eq "$(ld actions gsb-daily | jget actions.pickup)" "1" "still exactly one pickup artifact"

# Sibling cassette with the same approved full evidence: detail survives but
# the grid-7 finish can only join later review rounds.
open_pair gsb-detail near-strong.json
DETAIL_PLAN="$(ld plan gsb-detail --format full)"
printf '%s\n' "$DETAIL_PLAN" > "$RUN_DIR/gsb-detail-full-plan.json"
ld commit-plan gsb-detail "$RUN_DIR/gsb-detail-full-plan.json" >/dev/null
ld wake gsb-detail 2 >/dev/null
ld expose gsb-detail 5 >/dev/null
DETAIL_RECEIPT="$(ld pickup gsb-detail)"
printf '%s\n' "$DETAIL_RECEIPT" > "$RUN_DIR/gsb-detail-full-receipt.json"
assert_json "$DETAIL_RECEIPT" "at" "7" "full detail completes at grid 7 (after the grid-5 first review)"
assert_json "$DETAIL_RECEIPT" "width" "4" "full keeps four point samples"
DETAIL_READ="$(ld read-image "$RUN_DIR/gsb-detail-full-receipt.json")"
assert_json "$DETAIL_READ" "pixels" "[12,220,18,30]" "full read-image keeps point detail"
assert_json "$DETAIL_READ" "peak" "220" "full preserves the 220 highlight point"
assert_json "$DETAIL_READ" "tones.max_contrast" "208" "full contrast 220-12=208"

# Offline cross-format comparison at the preview common precision.  The two
# documents are the two compliant deliveries of one work-order material, so
# the portable comparison set carries the shared work-order film label.
python3 - "$RUN_DIR/compare-set.json" "$RUN_DIR/gsb-detail-full-receipt.json" \
        "$RUN_DIR/gsb-daily-preview-receipt.json" <<'PY'
import json, sys
out_path, full_path, preview_path = sys.argv[1:]
full = json.load(open(full_path, encoding='utf-8'))
preview = json.load(open(preview_path, encoding='utf-8'))
full['film'] = preview['film'] = 'gsb-strong-format-pair'
with open(out_path, 'w', encoding='utf-8') as handle:
    json.dump([full, preview], handle)
PY
COMPARE="$(ld compare-images "$RUN_DIR/compare-set.json")"
assert_json "$COMPARE" "comparisons.0.width_compared" "2" "compare-images reduces full to preview precision"
assert_json "$COMPARE" "comparisons.0.same_samples" "true" "averaged full pairs equal the actual preview pixels"
assert_json "$COMPARE" "comparisons.0.observations.0.delta" "0" "common station 0 delta zero"
assert_json "$COMPARE" "comparisons.0.observations.1.delta" "0" "common station 1 delta zero"
ok "tradeoff shown with real artifacts: preview at grid 5 [116,24] vs full at grid 7 [12,220,18,30]"

# ---------------------------------------------------------------------------
# Step 4: same approved full plan, normal start (grid 2) vs slow start
# (grid 4), compared through the actual pickup entry.
# ---------------------------------------------------------------------------
echo "-- step 4: normal grid-2 start vs slow grid-4 start at the pickup entry"
open_pair gsb-full-ok near-strong.json
FULL_OK_PLAN="$(ld plan gsb-full-ok --format full)"
printf '%s\n' "$FULL_OK_PLAN" > "$RUN_DIR/gsb-full-ok-plan.json"
ld commit-plan gsb-full-ok "$RUN_DIR/gsb-full-ok-plan.json" >/dev/null
ld wake gsb-full-ok 2 >/dev/null
ld expose gsb-full-ok 5 >/dev/null
FULL_OK_RECEIPT="$(ld pickup gsb-full-ok)"
printf '%s\n' "$FULL_OK_RECEIPT" > "$RUN_DIR/gsb-full-ok-receipt.json"
assert_json "$FULL_OK_RECEIPT" "at" "7" "normal start: full signed at grid 7 <= due 8"
assert_json "$FULL_OK_RECEIPT" "format" "full" "normal start yields the approved full artifact"

open_pair gsb-full-late near-strong.json
FULL_LATE_PLAN="$(ld plan gsb-full-late --format full)"
printf '%s\n' "$FULL_LATE_PLAN" > "$RUN_DIR/gsb-full-late-plan.json"
ld commit-plan gsb-full-late "$RUN_DIR/gsb-full-late-plan.json" >/dev/null
ld wake gsb-full-late 4 >/dev/null          # 第 4 格慢启动
ld expose gsb-full-late 5 >/dev/null        # actual completion stamp = 9
LATE_STATUS="$(ld status gsb-full-late)"
assert_json "$LATE_STATUS" "box.now" "9" "slow start physically reaches completion grid 9"
assert_json "$LATE_STATUS" "box.phase" "ready" "exposure itself completed"
expect_reject "after receiving window due 8" ld pickup gsb-full-late
LATE_AFTER="$(ld status gsb-full-late)"
assert_json "$LATE_AFTER" "receipt" "null" "late cassette has no receipt after refusal"
assert_eq "$(ld actions gsb-full-late | action_count pickup)" "None" "no pickup event was recorded for the late artifact"
# Repeated pickup through the same entry keeps refusing (no ticket is born).
expect_reject "after receiving window due 8" ld pickup gsb-full-late
ok "actual completion > due is unsignable even though installed plan evidence was correct"

# ---------------------------------------------------------------------------
# Step 5: shift handover across processes on the same SQLite library.
# ---------------------------------------------------------------------------
echo "-- step 5: cross-process handover with retained exposure dose"
# Box A: grid-2 qualified full, three lit grids, one dark grid, then the
# setup process exits; every command below is a fresh Python process.
open_pair gsb-hand-ok near-strong.json
HAND_OK_PLAN="$(ld plan gsb-hand-ok --format full)"
printf '%s\n' "$HAND_OK_PLAN" > "$RUN_DIR/gsb-hand-ok-plan.json"
ld commit-plan gsb-hand-ok "$RUN_DIR/gsb-hand-ok-plan.json" >/dev/null
ld wake gsb-hand-ok 2 >/dev/null
ld expose gsb-hand-ok 3 >/dev/null
ld pause gsb-hand-ok 1 >/dev/null          # now=6, spent=3, phase=dark
HAND_OK_SCHEDULE="$(ld delivery-time gsb-hand-ok)"
assert_json "$HAND_OK_SCHEDULE" "phase" "dark" "handover box A is parked dark"
assert_json "$HAND_OK_SCHEDULE" "remaining" "2" "two full grids remain after retained dose"
assert_json "$HAND_OK_SCHEDULE" "finish_if_continuous" "8" "continuing finishes exactly at due grid 8"
assert_json "$HAND_OK_SCHEDULE" "remaining_fits" "true" "box A can still catch the receiving window"
ld resume gsb-hand-ok > "$RUN_DIR/hand-ok-resume.json"
assert_json "$(cat "$RUN_DIR/hand-ok-resume.json")" "phase" "lit" "new process resumes the retained lamp position"
ld expose gsb-hand-ok 2 >/dev/null
HAND_OK_RECEIPT="$(ld pickup gsb-hand-ok)"
printf '%s\n' "$HAND_OK_RECEIPT" > "$RUN_DIR/gsb-hand-ok-receipt.json"
assert_json "$HAND_OK_RECEIPT" "format" "full" "box A collected the complete full strip"
assert_json "$HAND_OK_RECEIPT" "at" "8" "box A signed exactly on the due grid"
assert_json "$HAND_OK_RECEIPT" "pgm" $'P2\n4 1\n255\n12 220 18 30' "box A full grayscale payload intact"
# Original cassette and original ticket read back across processes:
assert_eq "$(ld bound-plan gsb-hand-ok | jget plan.format)" "full" "original plan ticket reads back from the library"
ld commit-plan gsb-hand-ok "$RUN_DIR/gsb-hand-ok-plan.json" > "$RUN_DIR/hand-ok-resend.json"
assert_json "$(cat "$RUN_DIR/hand-ok-resend.json")" "proof.certain" "3" "original ticket re-sent across processes is the same frozen plan"
ld pickup gsb-hand-ok > "$RUN_DIR/hand-ok-pickup-readback.json"
cmp -s "$RUN_DIR/hand-ok-pickup-readback.json" "$RUN_DIR/gsb-hand-ok-receipt.json" && ok "original receipt read back identically in a new process"
HAND_OK_INTEGRITY="$(ld integrity gsb-hand-ok)"
assert_json "$HAND_OK_INTEGRITY" "matches" "true" "event reconstruction matches the persisted box A state"
assert_json "$HAND_OK_INTEGRITY" "counts.pickup" "1" "box A has exactly one pickup"

# Box B: same start/dose but the dark stop is one grid longer.
open_pair gsb-hand-late near-strong.json
HAND_LATE_PLAN="$(ld plan gsb-hand-late --format full)"
printf '%s\n' "$HAND_LATE_PLAN" > "$RUN_DIR/gsb-hand-late-plan.json"
ld commit-plan gsb-hand-late "$RUN_DIR/gsb-hand-late-plan.json" >/dev/null
ld wake gsb-hand-late 2 >/dev/null
ld expose gsb-hand-late 3 >/dev/null
ld pause gsb-hand-late 2 >/dev/null        # now=7, spent=3, phase=dark
HAND_LATE_SCHEDULE="$(ld delivery-time gsb-hand-late)"
assert_json "$HAND_LATE_SCHEDULE" "remaining" "2" "box B still owes two lit grids"
assert_json "$HAND_LATE_SCHEDULE" "finish_if_continuous" "9" "box B would finish at grid 9"
assert_json "$HAND_LATE_SCHEDULE" "remaining_fits" "false" "box B cannot catch the window at takeover"
expect_reject "remaining exposure cannot finish inside the receiving window" ld resume gsb-hand-late
expect_reject "not ready" ld pickup gsb-hand-late
HAND_LATE_STATUS="$(ld status gsb-hand-late)"
assert_json "$HAND_LATE_STATUS" "box.phase" "dark" "box B stays at the dark scene record"
assert_json "$HAND_LATE_STATUS" "box.now" "7" "box B clock stays at the extended pause end"
assert_json "$HAND_LATE_STATUS" "box.spent" "3" "box B retains its three completed dose grids"
assert_json "$HAND_LATE_STATUS" "receipt" "null" "box B produced no pickup artifact"
assert_eq "$(ld actions gsb-hand-late | action_count pickup)" "None" "box B has no pickup event"
HAND_LATE_EVENTS="$(ld events gsb-hand-late)"
assert_json "$HAND_LATE_EVENTS" "events.6.verb" "pause" "box B history ends at the pause record"
assert_json "$(ld integrity gsb-hand-late)" "matches" "true" "box B on-site records are internally consistent"
ok "extended-stop box keeps scene records and never yields a receipt"

# ---------------------------------------------------------------------------
# Step 6: HTTP entry reaches the same Workbench and enforces the same gate.
# ---------------------------------------------------------------------------
echo "-- step 6: HTTP entry (healthz + late pickup 400 + evidence POST)"
python3 -m lanterndesk --db "$DB" serve --host 127.0.0.1 --port "$HTTP_PORT" >"$RUN_DIR/http.log" 2>&1 &
HTTP_PID=$!
cleanup_http() { kill "$HTTP_PID" 2>/dev/null || true; wait "$HTTP_PID" 2>/dev/null || true; }
trap cleanup_http EXIT
python3 - "$HTTP_PORT" <<'PY'
import json, sys, time, urllib.request, urllib.error
port = sys.argv[1]
base = f'http://127.0.0.1:{port}'
for _ in range(50):
    try:
        with urllib.request.urlopen(base + '/healthz', timeout=1) as r:
            assert r.status == 200 and json.loads(r.read())['ok'] is True
        break
    except OSError:
        time.sleep(0.1)
else:
    raise SystemExit('HTTP server did not become ready')

def post(path, body):
    data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(base + path, data=data, method='POST',
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())

status, payload = post('/strips/gsb-full-late/pickup', None)
assert status == 400 and 'after receiving window due 8' in payload['error'], (status, payload)
print('  ok  HTTP POST /strips/gsb-full-late/pickup -> 400 window error')
status, payload = post('/strips/gsb-weak/plan', 'full')
assert status == 400 and 'insufficient assured' in payload['error'], (status, payload)
print('  ok  HTTP POST /strips/gsb-weak/plan full -> 400 evidence error')
status, payload = post('/strips/gsb-strong/forecast', 3)
assert status == 200 and payload['certain'] == 3 and payload['possible'] == 3, (status, payload)
print('  ok  HTTP POST /strips/gsb-strong/forecast 3 -> (3,3,4)')
PY
ok "HTTP and CLI share the same evidence and sign-off rules"
cleanup_http
trap - EXIT

echo
echo "== ALL WALKTHROUGH CHECKS PASSED =="
echo "Shell assertions passed: $PASS (the HTTP block runs 4 more asserts inside Python)."
echo "Artifacts and receipts are retained under: $RUN_DIR"
echo "Key receipts:"
echo "  strong daily preview (grid 5): $RUN_DIR/gsb-daily-preview-receipt.json"
echo "  strong detail full   (grid 7): $RUN_DIR/gsb-detail-full-receipt.json"
echo "  normal full pickup   (grid 7): $RUN_DIR/gsb-full-ok-receipt.json"
echo "  handover-ok full     (grid 8): $RUN_DIR/gsb-hand-ok-receipt.json"
