// Command reasoning-fetch acquires pinned public reasoning archives and inventories them locally.
package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/signal"
	"time"
)

const (
	babiCardCommit = "021d7aeb7307b7856dd0632f92827bc607dc2f1b"
	prontoCommit   = "0a6412b6fddf46324a1cb96e066dd7b3d89b87d6"
	prontoRaw      = "https://raw.githubusercontent.com/asaparov/prontoqa/" + prontoCommit + "/"

	babiArchive   = "babi/babi_tasks_1-20_v1-2.tar.gz"
	prontoArchive = "prontoqa/generated_ood_data.zip"
)

type dataset struct {
	Name        string `json:"name"`
	Version     string `json:"version"`
	Repository  string `json:"author_repository"`
	MetadataRef string `json:"metadata_revision"`
	License     string `json:"license"`
	LicenseURL  string `json:"license_url"`
	LicensePath string `json:"license_path"`
	Attribution string `json:"attribution"`
	Scope       string `json:"local_scope"`
}

type acquiredFile struct {
	download
	Retrieved time.Time `json:"retrieved_utc"`
}

type sourceManifest struct {
	Schema           int               `json:"schema_version"`
	State            string            `json:"state"`
	Datasets         []dataset         `json:"datasets"`
	Files            []acquiredFile    `json:"files"`
	BabiInventory    []babiMember      `json:"babi_inventory"`
	ProntoInventory  []zipMember       `json:"prontoqa_inventory"`
	Excluded         map[string]string `json:"excluded"`
	RetrievalTime    string            `json:"retrieval_time_basis"`
	OfficialTestRule string            `json:"official_test_rule"`
}

var pinnedFiles = []download{
	{babiArchive, "https://s3.amazonaws.com/text-datasets/babi_tasks_1-20_v1-2.tar.gz", 11745123, "84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c"},
	{"babi/dataset-card.md", "https://huggingface.co/datasets/facebook/babi_qa/raw/" + babiCardCommit + "/README.md", 105707, "bf7ca1f8db223dc784ad5bad81d1576606a0c1a75b40641ee1f7da85ba7a7b00"},
	{"babi/CC-BY-3.0.txt", "https://creativecommons.org/licenses/by/3.0/legalcode.txt", 19467, "e6bc9e9c474700b708f568bac9e5a8a9bcb2b1dad53442f5ba449fcb848b8e76"},
	{prontoArchive, prontoRaw + "generated_ood_data.zip", 5431791, "0becba04e1e1eb80593709c6a3db2a46badd5587a29587ffaeb68ed5068c9de9"},
	{"prontoqa/LICENSE", prontoRaw + "LICENSE", 11346, "4a79e06d1d3a7e4e27d51ca1e9e2af85e57d8a77b436c205189251b3c1402e3f"},
	{"prontoqa/README.md", prontoRaw + "README.md", 4783, "dcdc781ddedfae3fce183b817affeeb737f640fa88b3d3dc4ec63ed35d9ff59d"},
}

var sources = []dataset{
	{
		Name: "bAbI Tasks 1–20", Version: "v1-2", Repository: "https://github.com/facebookarchive/bAbI-tasks", MetadataRef: babiCardCommit,
		License: "CC-BY-3.0", LicenseURL: "https://creativecommons.org/licenses/by/3.0/", LicensePath: "babi/CC-BY-3.0.txt",
		Attribution: "Jason Weston, Antoine Bordes, Sumit Chopra, Alexander M. Rush, Bart van Merriënboer, Armand Joulin, and Tomas Mikolov, Towards AI-Complete Question Answering: A Set of Prerequisite Toy Tasks (https://arxiv.org/abs/1502.05698), and Facebook Research bAbI creators as listed in babi/dataset-card.md.",
		Scope:       "Original v1-2 mirror archive plus byte-identical en-10k qa1/2/3/9/10/18 train and official-test excerpts as separate files. Only train stories are sampled in this manifest.",
	},
	{
		Name: "PrOntoQA-OOD", Version: prontoCommit, Repository: "https://github.com/asaparov/prontoqa", MetadataRef: prontoCommit,
		License: "Apache-2.0", LicenseURL: "https://github.com/asaparov/prontoqa/blob/" + prontoCommit + "/LICENSE", LicensePath: "prontoqa/LICENSE",
		Attribution: "Abulhair Saparov, Richard Yuanzhe Pang, Vishakh Padmakumar, Nitish Joshi, Seyed Mehran Kazemi, Najoung Kim, and He He, Testing the General Deductive Reasoning Capacity of Large Language Models Using OOD Examples (https://arxiv.org/abs/2305.15269). See prontoqa/README.md for both citations.",
		Scope:       "Original generated_ood_data.zip and repository license/README at the same author commit. The README records a 2024-10-17 regeneration. ZIP members were inventoried without writing extracted files.",
	},
}

func main() {
	out := flag.String("out", "data/reasoning-sources/v1", "directory for the pinned archive snapshot and manifest")
	flag.Parse()
	if flag.NArg() != 0 {
		flag.Usage()
		os.Exit(2)
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	client := &http.Client{
		Timeout: 2 * time.Minute,
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			if len(via) >= 5 || req.URL.Scheme != "https" || req.URL.User != nil {
				return fmt.Errorf("unsafe or excessive source redirect")
			}
			return nil
		},
	}
	if err := acquire(ctx, client, *out, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "reasoning-fetch:", err)
		os.Exit(1)
	}
}

func acquire(ctx context.Context, client *http.Client, out string, log io.Writer) error {
	if err := os.MkdirAll(out, 0o755); err != nil {
		return err
	}
	root, err := os.OpenRoot(out)
	if err != nil {
		return err
	}
	defer root.Close()
	manifest := sourceManifest{
		Schema:   1,
		State:    "acquired and inspected; no Chinese conversion, dataset mixing or model training performed",
		Datasets: sources,
		Excluded: map[string]string{
			"ProofWriter": "Independent dataset license has not been confirmed.",
			"GSM8K":       "Deferred to later arithmetic research.",
			"FOLIO":       "Deferred pending version, licensing and task-suitability review.",
		},
		RetrievalTime:    "UTC modification time of the verified original download, retained when the same local files are reused.",
		OfficialTestRule: "Official test bytes are preserved separately. Their inventory is limited to file sizes, hashes and counts. Exclude them from training and adaptation.",
	}
	for _, file := range pinnedFiles {
		stamp, reused, err := fetchFile(ctx, client, root, file)
		if err != nil {
			return fmt.Errorf("%s from %s: %w", file.Path, file.URL, err)
		}
		manifest.Files = append(manifest.Files, acquiredFile{file, stamp})
		action := "fetched"
		if reused {
			action = "verified existing"
		}
		fmt.Fprintf(log, "%s %s (%d bytes, SHA256 %s)\n", action, file.Path, file.Size, file.SHA256)
	}
	manifest.BabiInventory, err = extractBabi(root, babiArchive, productionLimits)
	if err != nil {
		return fmt.Errorf("inventory bAbI: %w", err)
	}
	manifest.ProntoInventory, err = inventoryZip(root, prontoArchive, productionLimits)
	if err != nil {
		return fmt.Errorf("inventory PrOntoQA: %w", err)
	}
	if err := writeJSON(root, "manifest.json", manifest); err != nil {
		return err
	}
	fmt.Fprintf(log, "wrote manifest.json with %d bAbI files and %d PrOntoQA ZIP entries\n", len(manifest.BabiInventory), len(manifest.ProntoInventory))
	return nil
}
