package main

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"time"
)

// Package is the manifest shipped in every bundle (package.json) and kept in the shared store.
type Package struct {
	PackageVersion string       `json:"package_version"`
	API            int          `json:"api"`
	Runtime        RuntimeSpec  `json:"runtime"`
	Models         []ModelSpec  `json:"models"`
	Server         ServerConfig `json:"server"`
}

type RuntimeSpec struct {
	ID       string   `json:"id"`       // e.g. llama-b12844; files live in runtime/<id>/<backend>/
	Backends []string `json:"backends"` // subset of cuda, vulkan, cpu
	// Downloads lists, per backend, release archives that 'pi-host fetch' downloads when the bundle does not
	// carry that backend's files (public bundles leave out NVIDIA's CUDA runtime and fetch it from llama.cpp).
	Downloads map[string][]RuntimeDownload `json:"downloads,omitempty"`
}

// RuntimeDownload is one zip archive; only llama-server, libraries and licence files are extracted from it.
type RuntimeDownload struct {
	URL    string `json:"url"`
	Size   int64  `json:"size"`
	SHA256 string `json:"sha256"`
}

type ModelSpec struct {
	ID     string `json:"id"`
	Role   string `json:"role"` // main | draft
	File   string `json:"file"`
	Size   int64  `json:"size"`
	SHA256 string `json:"sha256"`
	URL    string `json:"url,omitempty"`
}

type ServerConfig struct {
	Ctx              int      `json:"ctx"`
	Parallel         int      `json:"parallel"`
	SleepIdleSeconds int      `json:"sleep_idle_seconds"`
	MinFreeVRAMMiB   int      `json:"min_free_vram_mib"`
	DraftNMax        int      `json:"draft_n_max"`
	NoDraftOnCPU     bool     `json:"no_draft_on_cpu"`
	CPUThreads       int      `json:"cpu_threads"`
	Alias            string   `json:"alias"`
	ExtraArgs        []string `json:"extra_args"`
}

// HostInfo is written to host.json by the running host; SDKs read it to connect.
type HostInfo struct {
	API         int    `json:"api"`
	HostVersion string `json:"host_version"`
	Package     string `json:"package_version"`
	PID         int    `json:"pid"`
	ServerPID   int    `json:"server_pid"`
	BaseURL     string `json:"base_url"`
	Port        int    `json:"port"`
	Token       string `json:"token"`
	Backend     string `json:"backend"`
	Device      string `json:"device,omitempty"`
	DeviceName  string `json:"device_name,omitempty"`
	Model       string `json:"model"`
	Draft       bool   `json:"draft"`
	Ctx         int    `json:"ctx"`
	Parallel    int    `json:"parallel"`
	StartedAt   string `json:"started_at"`
}

func defaultServer(s ServerConfig) ServerConfig {
	if s.Ctx == 0 {
		s.Ctx = 32768
	}
	if s.Parallel == 0 {
		s.Parallel = 4
	}
	if s.SleepIdleSeconds == 0 {
		s.SleepIdleSeconds = 300
	}
	if s.MinFreeVRAMMiB == 0 {
		s.MinFreeVRAMMiB = 3500
	}
	if s.DraftNMax == 0 {
		s.DraftNMax = 2
	}
	if s.Alias == "" {
		s.Alias = "gemma-4-e2b"
	}
	return s
}

// Home is the shared store: %LOCALAPPDATA%\PackagedIntelligence unless PI_HOME is set.
func Home() string {
	if h := os.Getenv("PI_HOME"); h != "" {
		return h
	}
	if runtime.GOOS == "windows" {
		if la := os.Getenv("LOCALAPPDATA"); la != "" {
			return filepath.Join(la, "PackagedIntelligence")
		}
	}
	if d, err := os.UserCacheDir(); err == nil {
		return filepath.Join(d, "PackagedIntelligence")
	}
	return filepath.Join(os.TempDir(), "PackagedIntelligence")
}

func homePath(parts ...string) string { return filepath.Join(append([]string{Home()}, parts...)...) }

func exeName(base string) string {
	if runtime.GOOS == "windows" {
		return base + ".exe"
	}
	return base
}

func readPackage(dir string) (*Package, error) {
	b, err := os.ReadFile(filepath.Join(dir, "package.json"))
	if err != nil {
		return nil, err
	}
	var p Package
	if err := json.Unmarshal(b, &p); err != nil {
		return nil, fmt.Errorf("package.json in %s: %w", dir, err)
	}
	p.Server = defaultServer(p.Server)
	return &p, nil
}

func (p *Package) model(role string) *ModelSpec {
	for i := range p.Models {
		if p.Models[i].Role == role {
			return &p.Models[i]
		}
	}
	return nil
}

func readHostFile() (*HostInfo, error) {
	b, err := os.ReadFile(homePath("host.json"))
	if err != nil {
		return nil, err
	}
	var h HostInfo
	if err := json.Unmarshal(b, &h); err != nil {
		return nil, err
	}
	return &h, nil
}

func writeFileAtomic(path string, data []byte) error {
	tmp := path + ".tmp" + strconv.Itoa(os.Getpid())
	if err := os.WriteFile(tmp, data, 0o600); err != nil {
		return err
	}
	return replaceFile(tmp, path)
}

func randomToken() string {
	b := make([]byte, 24)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return hex.EncodeToString(b)
}

// compareVersions compares dotted numeric versions ("0.10.2" > "0.9.9").
func compareVersions(a, b string) int {
	as, bs := strings.Split(a, "."), strings.Split(b, ".")
	for i := 0; i < len(as) || i < len(bs); i++ {
		var x, y int
		if i < len(as) {
			x, _ = strconv.Atoi(as[i])
		}
		if i < len(bs) {
			y, _ = strconv.Atoi(bs[i])
		}
		if x != y {
			if x < y {
				return -1
			}
			return 1
		}
	}
	return 0
}

func fileSHA256(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

// copyFileVerified copies src to dst via dst.part, checking size and (if given) sha256 on the fly.
func copyFileVerified(src, dst string, size int64, sha string) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	return writeVerified(in, dst, size, sha)
}

func writeVerified(r io.Reader, dst string, size int64, sha string) error {
	if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
		return err
	}
	part := dst + ".part"
	out, err := os.Create(part)
	if err != nil {
		return err
	}
	h := sha256.New()
	n, err := io.Copy(io.MultiWriter(out, h), r)
	cerr := out.Close()
	if err == nil {
		err = cerr
	}
	if err == nil && size > 0 && n != size {
		err = fmt.Errorf("%s: size %d, expected %d", filepath.Base(dst), n, size)
	}
	if err == nil && sha != "" && !strings.EqualFold(hex.EncodeToString(h.Sum(nil)), sha) {
		err = fmt.Errorf("%s: sha256 mismatch", filepath.Base(dst))
	}
	if err != nil {
		os.Remove(part)
		return err
	}
	return replaceFile(part, dst)
}

func copyTree(src, dst string) error {
	return filepath.Walk(src, func(p string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(src, p)
		target := filepath.Join(dst, rel)
		if info.IsDir() {
			return os.MkdirAll(target, 0o755)
		}
		return copyFileVerified(p, target, info.Size(), "")
	})
}

func fileSize(p string) int64 {
	st, err := os.Stat(p)
	if err != nil {
		return -1
	}
	return st.Size()
}

func exists(p string) bool { _, err := os.Stat(p); return err == nil }

var errNotInstalled = errors.New("PackagedIntelligence is not installed: run with --bundle pointing at an app bundle, or run 'pi-host install'")

func logf(format string, a ...any) {
	line := time.Now().Format("2006-01-02 15:04:05 ") + fmt.Sprintf(format, a...) + "\n"
	os.MkdirAll(homePath("logs"), 0o755)
	if f, err := os.OpenFile(homePath("logs", "host.log"), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644); err == nil {
		f.WriteString(line)
		f.Close()
	}
}
