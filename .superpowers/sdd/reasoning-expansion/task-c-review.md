# Task C — public reasoning source acquisition review

日期：2026-11-27。

## Verdict

- **Specification: PASS for acquisition, preservation and provenance.** No Critical, Important, or Minor defects found against `task-c-brief.md` and `docs/reasoning-expansion-plan.md` section 3.
- **Engineering quality: PASS for the reviewed scope.** Downloads are content-pinned and bounded; partial transfers are verified before publication; archive handling confines writes and rejects unsafe members. Collection success is accurately separated from conversion, training and model capability.

Reviewed only `cmd/reasoning-fetch/*`, the source manifest, the preserved bAbI data card/CC BY text and PrOntoQA README/LICENSE, and the task report. No Task B files, server files, models, source archives or official-test files were modified. The acquisition command itself was not rerun during this review.

## Findings

No actionable implementation defects found.

## Requirement evidence

| Requirement / risk | Assessment |
|---|---|
| Pure-Go acquisition | Production command imports only Go standard-library packages. No Python/Lua generator, credentials, model training or runtime answer solver is invoked. |
| Source/version/attribution | bAbI uses the explicit v1-2 S3 mirror and pinned SHA; its data card is pinned to commit `021d7aeb7307b7856dd0632f92827bc607dc2f1b`. The local card explicitly declares CC BY 3.0, and that license text plus author attribution are retained. PrOntoQA archive, README and Apache 2.0 LICENSE URLs all use commit `0a6412b6fddf46324a1cb96e066dd7b3d89b87d6`; the README records the 2024-10-17 regeneration. |
| Integrity and existing-file reuse | Each of six assets has an exact size/SHA pin. Completed files are reused only after type, size and full SHA verification. A new file is published only after complete-file verification; a corrupt replacement does not become a verified complete asset. |
| Partial resume | Receipt binds URL and expected SHA. Resume uses Range and a strong quoted ETag for If-Range when available. The response must have the exact requested Content-Range/length and matching stored ETag. Ignored Range uses a fresh full response; changed identity, invalid range, 416 or resumed hash mismatch triggers an unconditional retry. Full-file SHA remains decisive even without an ETag. Fresh resumed/restarted-transfer fixtures passed. |
| HTTP/resource bounds | Production requests have a two-minute client timeout, interrupt context, identity transfer encoding, bounded redirects restricted to HTTPS/no URL credentials, fixed expected response lengths, and a remaining+1 byte read bound. TAR/ZIP limits are 64 MiB per member, 256 MiB total and 4096 entries. |
| Safe archive handling | `os.Root` confines production filesystem operations. Archive names reject traversal components, absolute/empty components, Windows separators/devices/control characters and case-insensitive duplicates. TAR links and nonregular members are rejected; selected files are staged. The gzip stream is drained within its bound for integrity checking. ZIP is inventoried without extraction and each member is fully read through the bounded CRC-verifying reader. Fresh path/type/size/CRC fixtures passed. |
| Selective bAbI preservation | Selection is exactly English en-10k qa1/2/3/9/10/18, each train and official test. Outputs are separated as `train/` and `official-test/`. Only first train stories receive bounded snippets; official-test entries contain sizes/hashes/counts without question snippets. Existing matching extracted files are skipped rather than rewritten. |
| Honest scope and exclusions | Manifest states acquired/inspected, with no Chinese conversion, mixing or training. PrOntoQA is retained/inventoried rather than imported into training. ProofWriter is deferred for independent data-license confirmation; GSM8K/FOLIO remain deferred. No new semantic conversion or performance claim is made. |

## Fresh verification

Independent read-only size/SHA verification of all six local raw assets against `manifest.json` passed:

| Asset | Bytes | Result |
|---|---:|---|
| bAbI tar.gz | 11,745,123 | size and SHA match |
| bAbI data card | 105,707 | size and SHA match |
| CC BY 3.0 text | 19,467 | size and SHA match |
| PrOntoQA ZIP | 5,431,791 | size and SHA match |
| PrOntoQA LICENSE | 11,346 | size and SHA match |
| PrOntoQA README | 4,783 | size and SHA match |

Archive hashes are `84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c` and `0becba04e1e1eb80593709c6a3db2a46badd5587a29587ffaeb68ed5068c9de9`, respectively.

Only four affected fixture tests were rerun; they use httptest and temporary directories, not the preserved source directory:

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test ./cmd/reasoning-fetch -count=1 -run '^(TestFetchResumesAndVerifiesCompleteFile|TestFetchRestartsUnsafeResume|TestBabiRejectsUnsafeOrOversizeArchive|TestZipInventoryChecksPathModeSizeAndCRC)$' -v
```

Exit 0; all four tests and their subcases passed. Package output: `ok tinygpt/cmd/reasoning-fetch 3.836s`. No broad suite, live downloads or source extraction was rerun.

The implementer separately reports actual HTTPS acquisition, a second run reusing all six verified files with unchanged manifest SHA/test mtimes, focused package tests/vet, and independent archive-byte/CRC/statistics verification. Those archive-processing and network runs were read as existing evidence and not repeated here.

## Documented limitations retained

- The bAbI S3 hash pins inspected mirror bytes; it is not represented as a publisher-signed checksum. PrOntoQA uses a source commit pin.
- UTC retrieval metadata is based on verified original files' modification times. Copying these assets elsewhere should preserve the original manifest rather than treating new mtimes as historical download evidence.
- One process owns an acquisition output directory. Atomic per-file publication is not a multi-process locking/transaction scheme.
- Official-test preservation and inventory do not authorize using its examples for training or tuning. Future conversion must preserve that separation and validate task semantics independently.

No Chinese adaptation, formal-test answering, training result or model reasoning capability is approved by this review.
