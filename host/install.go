package main

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

// Install copies whatever the shared store is missing from an app bundle:
// pi-host itself (if the bundle's is newer), the runtime, the models and package.json.
// Models already present with the right size are not copied again.
func Install(bundle, app string) error {
	bundle, _ = filepath.Abs(bundle)
	bp, err := readPackage(bundle)
	if err != nil {
		return fmt.Errorf("reading bundle: %w", err)
	}
	if err := os.MkdirAll(Home(), 0o755); err != nil {
		return err
	}
	unlock, err := lockFile(homePath("install.lock"), 10*time.Minute)
	if err != nil {
		return fmt.Errorf("install lock: %w", err)
	}
	defer unlock()

	cur, _ := readPackage(Home())
	newer := cur == nil || compareVersions(bp.PackageVersion, cur.PackageVersion) > 0

	// runtime
	rtDst := homePath("runtime", bp.Runtime.ID)
	for _, be := range bp.Runtime.Backends {
		src := filepath.Join(bundle, "runtime", bp.Runtime.ID, be)
		dst := filepath.Join(rtDst, be)
		if exists(filepath.Join(dst, exeName("llama-server"))) || !exists(src) {
			continue
		}
		logf("install: runtime %s/%s from %s", bp.Runtime.ID, be, bundle)
		tmp := dst + ".installing"
		os.RemoveAll(tmp)
		if err := copyTree(src, tmp); err != nil {
			os.RemoveAll(tmp)
			return fmt.Errorf("copy runtime %s: %w", be, err)
		}
		if err := os.Rename(tmp, dst); err != nil {
			return err
		}
	}

	// models
	for _, m := range bp.Models {
		dst := homePath("models", m.File)
		if fileSize(dst) == m.Size {
			continue
		}
		src := filepath.Join(bundle, "models", m.File)
		if !exists(src) {
			continue // slim bundle: 'pi-host fetch' downloads it
		}
		logf("install: model %s from %s", m.File, bundle)
		if err := copyFileVerified(src, dst, m.Size, m.SHA256); err != nil {
			return fmt.Errorf("copy model %s: %w", m.File, err)
		}
	}

	// pi-host itself and the manifest
	if newer {
		self := filepath.Join(bundle, exeName("pi-host"))
		if exists(self) {
			dst := homePath("bin", exeName("pi-host"))
			if err := copyFileVerified(self, dst, 0, ""); err != nil {
				// a running older host keeps the file locked on Windows; it is replaced next time
				logf("install: could not replace pi-host (%v); keeping the old one", err)
			}
		}
		b, _ := json.MarshalIndent(bp, "", "  ")
		if err := writeFileAtomic(homePath("package.json"), b); err != nil {
			return err
		}
	} else if !exists(homePath("bin", exeName("pi-host"))) {
		if self := filepath.Join(bundle, exeName("pi-host")); exists(self) {
			copyFileVerified(self, homePath("bin", exeName("pi-host")), 0, "")
		}
	}

	if app != "" {
		reg := map[string]any{"app": app, "bundle": bundle, "package_version": bp.PackageVersion,
			"registered_at": time.Now().Format(time.RFC3339)}
		b, _ := json.MarshalIndent(reg, "", "  ")
		os.MkdirAll(homePath("apps"), 0o755)
		if err := writeFileAtomic(homePath("apps", app+".json"), b); err != nil {
			return err
		}
	}
	return nil
}

// missingModels lists models from the manifest that are not present in the store with the right size.
func missingModels(p *Package) []ModelSpec {
	return missingIn(p, homePath("models"))
}

func missingIn(p *Package, dir string) []ModelSpec {
	var out []ModelSpec
	for _, m := range p.Models {
		if fileSize(filepath.Join(dir, m.File)) != m.Size {
			out = append(out, m)
		}
	}
	return out
}

// Fetch downloads missing models over HTTPS (slim installers), verifying size and sha256, and any runtime the
// manifest lists under runtime.downloads that is not installed yet (the CUDA runtime, only if an NVIDIA GPU is found).
// With toBundle it fills the bundle's own models folder instead of the store, turning a slim bundle into a
// full one that works offline.
// FetchOptions are the manual paths for offline or locked-down PCs.
type FetchOptions struct {
	From      string // folder with already-downloaded files (model .gguf files, llama.cpp release zips); checked first
	ForceCUDA bool   // fetch the CUDA runtime even when no NVIDIA GPU is detected (building a bundle for other PCs)
}

func Fetch(bundle string, toBundle bool, opt FetchOptions) error {
	src := Home()
	if bundle != "" {
		src = bundle
	}
	p, err := readPackage(src)
	if err != nil {
		return errNotInstalled
	}
	dir := homePath("models")
	if toBundle {
		if bundle == "" {
			return fmt.Errorf("--to-bundle needs --bundle")
		}
		dir = filepath.Join(bundle, "models")
	}
	// Copy from another local copy first (store <-> bundle): no download needed.
	cands := []string{homePath("models")}
	if bundle != "" {
		cands = append(cands, filepath.Join(bundle, "models"))
	}
	if opt.From != "" {
		cands = append([]string{opt.From}, cands...)
	}
	var others []string
	for _, d := range cands {
		if a, _ := filepath.Abs(d); a != "" {
			if b, _ := filepath.Abs(dir); a != b {
				others = append(others, d)
			}
		}
	}
	// Runtimes the bundle does not carry (the CUDA runtime in public bundles).
	rtDir, rtOthers := homePath("runtime", p.Runtime.ID), []string{}
	if bundle != "" {
		rtOthers = append(rtOthers, filepath.Join(bundle, "runtime", p.Runtime.ID))
	}
	if toBundle {
		rtDir, rtOthers = filepath.Join(bundle, "runtime", p.Runtime.ID), []string{homePath("runtime", p.Runtime.ID)}
	}
	if err := fetchRuntimes(p, rtDir, rtOthers, opt); err != nil {
		return err
	}
	for _, m := range missingIn(p, dir) {
		copied := false
		for _, o := range others {
			src := filepath.Join(o, m.File)
			if fileSize(src) == m.Size {
				fmt.Fprintf(os.Stderr, "copying %s from %s (verifying sha256)\n", m.File, o)
				if err := copyFileVerified(src, filepath.Join(dir, m.File), m.Size, m.SHA256); err == nil {
					copied = true
					break
				} else {
					fmt.Fprintf(os.Stderr, "  local copy rejected: %v\n", err)
				}
			}
		}
		if copied {
			continue
		}
		if m.URL == "" {
			return fmt.Errorf("model %s is missing and has no download url", m.File)
		}
		fmt.Fprintf(os.Stderr, "downloading %s (%.2f GB)\n", m.File, float64(m.Size)/1e9)
		logf("fetch: %s", m.URL)
		resp, err := http.Get(m.URL)
		if err != nil {
			return err
		}
		if resp.StatusCode != 200 {
			resp.Body.Close()
			return fmt.Errorf("download %s: HTTP %d", m.File, resp.StatusCode)
		}
		err = writeVerified(&progressReader{r: resp.Body, total: m.Size, start: time.Now(), last: time.Now()},
			filepath.Join(dir, m.File), m.Size, m.SHA256)
		if err == nil {
			fmt.Fprintf(os.Stderr, "\r%s: done, sha256 verified%30s\n", m.File, "")
		}
		resp.Body.Close()
		if err != nil {
			return err
		}
	}
	return nil
}

// Uninstall removes an app's registration and, with purge, the models and runtime once no app is left.
func Uninstall(app string, purge bool) error {
	os.Remove(homePath("apps", app+".json"))
	left, _ := filepath.Glob(homePath("apps", "*.json"))
	if len(left) > 0 || !purge {
		fmt.Printf("unregistered %s; %d app(s) still use the shared model\n", app, len(left))
		return nil
	}
	Stop()
	for _, d := range []string{"models", "runtime", "logs"} {
		os.RemoveAll(homePath(d))
	}
	os.Remove(homePath("package.json"))
	fmt.Println("no apps left: removed models and runtime from", Home())
	return nil
}

// progressReader prints "1.23 / 3.35 GB (37%), 45 MB/s" to stderr every 2 seconds while a model downloads.
type progressReader struct {
	r           io.Reader
	n, total    int64
	start, last time.Time
}

func (p *progressReader) Read(b []byte) (int, error) {
	k, err := p.r.Read(b)
	p.n += int64(k)
	if now := time.Now(); now.Sub(p.last) >= 2*time.Second {
		p.last = now
		rate := float64(p.n) / now.Sub(p.start).Seconds() / 1e6
		eta := ""
		if rate > 0 {
			secs := float64(p.total-p.n) / (rate * 1e6)
			eta = fmt.Sprintf(", %s left", time.Duration(secs*float64(time.Second)).Round(time.Second))
		}
		fmt.Fprintf(os.Stderr, "\r  %.2f / %.2f GB (%d%%), %.1f MB/s%s   ", float64(p.n)/1e9, float64(p.total)/1e9,
			p.n*100/max64(p.total, 1), rate, eta)
	}
	return k, err
}

func max64(a, b int64) int64 {
	if a > b {
		return a
	}
	return b
}
