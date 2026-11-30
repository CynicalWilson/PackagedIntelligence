package main

import (
	"encoding/json"
	"fmt"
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

// Fetch downloads missing models over HTTPS (slim installers), verifying size and sha256.
// With toBundle it fills the bundle's own models folder instead of the store, turning a slim bundle into a
// full one that works offline.
func Fetch(bundle string, toBundle bool) error {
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
	for _, m := range missingIn(p, dir) {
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
		err = writeVerified(resp.Body, filepath.Join(dir, m.File), m.Size, m.SHA256)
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
