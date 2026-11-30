package main

import (
	"archive/zip"
	"fmt"
	"net/http"
	"os"
	"path"
	"path/filepath"
	"strings"
	"time"
)

// skipFiles are tools from the llama.cpp release zips that the host never runs (same list as build_bundle.py).
var skipFiles = map[string]bool{
	"llama-cli-impl.dll": true, "llama-bench-impl.dll": true, "llama-batched-bench-impl.dll": true,
	"llama-completion-impl.dll": true, "llama-perplexity-impl.dll": true, "llama-quantize-impl.dll": true,
	"llama-fit-params-impl.dll": true, "ggml-rpc-server.exe": true,
}

// keepRuntimeFile reports whether a file from a release zip belongs in a runtime folder:
// llama-server, shared libraries and licence texts.
func keepRuntimeFile(name string) bool {
	base := path.Base(strings.ReplaceAll(name, "\\", "/"))
	if base == "" || skipFiles[base] {
		return false
	}
	lower := strings.ToLower(base)
	return base == "llama-server.exe" || base == "llama-server" || strings.HasSuffix(lower, ".dll") ||
		strings.HasSuffix(lower, ".so") || strings.Contains(lower, ".so.") || strings.HasSuffix(lower, ".dylib") ||
		strings.HasPrefix(lower, "license")
}

// fetchRuntimes makes sure every backend that the manifest lists with downloads is present in rt
// (runtime/<id>/ of the store or of a bundle). It copies from another local copy first, then downloads,
// verifying size and sha256 of every archive before extracting it.
func fetchRuntimes(p *Package, rt string, others []string, opt FetchOptions) error {
	for _, be := range p.Runtime.Backends {
		dls := p.Runtime.Downloads[be]
		dst := filepath.Join(rt, be)
		if len(dls) == 0 || exists(filepath.Join(dst, exeName("llama-server"))) {
			continue
		}
		copied := false
		for _, o := range others {
			src := filepath.Join(o, be)
			if a, b := absPath(src), absPath(dst); a == b || !exists(filepath.Join(src, exeName("llama-server"))) {
				continue
			}
			fmt.Fprintf(os.Stderr, "copying the %s runtime from %s\n", be, o)
			if err := installTree(src, dst); err == nil {
				copied = true
				break
			}
		}
		if copied {
			continue
		}
		if be == "cuda" && !opt.ForceCUDA && !haveLocal(dls, opt.From) && !nvidiaPresent(rt, others) {
			fmt.Fprintln(os.Stderr, "no NVIDIA GPU found: skipping the CUDA runtime (Vulkan and CPU are used; --cuda fetches it anyway)")
			continue
		}
		if err := downloadRuntime(be, dls, dst, opt.From); err != nil {
			return err
		}
	}
	return nil
}

func downloadRuntime(be string, dls []RuntimeDownload, dst, from string) error {
	tmp := dst + ".installing"
	os.RemoveAll(tmp)
	if err := os.MkdirAll(tmp, 0o755); err != nil {
		return err
	}
	for _, d := range dls {
		name := path.Base(d.URL)
		zipPath := filepath.Join(tmp, name+".download")
		if local := filepath.Join(from, name); from != "" && fileSize(local) == d.Size {
			fmt.Fprintf(os.Stderr, "using %s (verifying sha256)\n", local)
			err := copyFileVerified(local, zipPath, d.Size, d.SHA256)
			if err == nil {
				err = extractRuntime(zipPath, tmp)
			}
			os.Remove(zipPath)
			if err != nil {
				os.RemoveAll(tmp)
				return fmt.Errorf("%s runtime from %s: %w", be, local, err)
			}
			continue
		}
		fmt.Fprintf(os.Stderr, "downloading %s runtime: %s (%.0f MB)\n", be, name, float64(d.Size)/1e6)
		logf("fetch: %s", d.URL)
		resp, err := http.Get(d.URL)
		if err != nil {
			os.RemoveAll(tmp)
			return err
		}
		if resp.StatusCode != 200 {
			resp.Body.Close()
			os.RemoveAll(tmp)
			return fmt.Errorf("download %s: HTTP %d", name, resp.StatusCode)
		}
		err = writeVerified(&progressReader{r: resp.Body, total: d.Size, start: time.Now(), last: time.Now()},
			zipPath, d.Size, d.SHA256)
		resp.Body.Close()
		if err == nil {
			fmt.Fprintf(os.Stderr, "\r%s: done, sha256 verified%30s\n", name, "")
			err = extractRuntime(zipPath, tmp)
		}
		os.Remove(zipPath)
		if err != nil {
			os.RemoveAll(tmp)
			return fmt.Errorf("%s runtime: %w", be, err)
		}
	}
	if !exists(filepath.Join(tmp, exeName("llama-server"))) {
		os.RemoveAll(tmp)
		return fmt.Errorf("%s runtime: the downloaded archives contain no %s", be, exeName("llama-server"))
	}
	os.RemoveAll(dst)
	return os.Rename(tmp, dst)
}

// extractRuntime unpacks the files keepRuntimeFile accepts, flattened into dir (the release zips are flat).
func extractRuntime(zipPath, dir string) error {
	z, err := zip.OpenReader(zipPath)
	if err != nil {
		return err
	}
	defer z.Close()
	for _, f := range z.File {
		if f.FileInfo().IsDir() || !keepRuntimeFile(f.Name) {
			continue
		}
		base := path.Base(strings.ReplaceAll(f.Name, "\\", "/"))
		r, err := f.Open()
		if err != nil {
			return err
		}
		err = writeVerified(r, filepath.Join(dir, base), int64(f.UncompressedSize64), "")
		r.Close()
		if err != nil {
			return err
		}
	}
	return nil
}

// haveLocal reports whether every archive is in the --from folder with the right size.
func haveLocal(dls []RuntimeDownload, from string) bool {
	if from == "" {
		return false
	}
	for _, d := range dls {
		if fileSize(filepath.Join(from, path.Base(d.URL))) != d.Size {
			return false
		}
	}
	return true
}

func installTree(src, dst string) error {
	tmp := dst + ".installing"
	os.RemoveAll(tmp)
	if err := copyTree(src, tmp); err != nil {
		os.RemoveAll(tmp)
		return err
	}
	os.RemoveAll(dst)
	return os.Rename(tmp, dst)
}

// nvidiaPresent asks an installed Vulkan llama-server for the GPU list. Without one it cannot tell, and
// assumes yes so that 'fetch' stays complete.
func nvidiaPresent(rt string, others []string) bool {
	for _, d := range append([]string{rt}, others...) {
		exe := filepath.Join(d, "vulkan", exeName("llama-server"))
		if !exists(exe) {
			continue
		}
		devs, err := listDevices(exe)
		if err != nil {
			continue
		}
		for _, dv := range devs {
			if strings.Contains(strings.ToLower(dv.Name), "nvidia") {
				return true
			}
		}
		return false
	}
	return true
}

func absPath(p string) string {
	a, err := filepath.Abs(p)
	if err != nil {
		return p
	}
	return a
}
