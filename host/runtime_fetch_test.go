package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

func testZip(t *testing.T, files map[string]string) []byte {
	t.Helper()
	var buf bytes.Buffer
	w := zip.NewWriter(&buf)
	for name, body := range files {
		f, err := w.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		f.Write([]byte(body))
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	return buf.Bytes()
}

func serve(t *testing.T, files map[string][]byte) *httptest.Server {
	t.Helper()
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, ok := files[r.URL.Path]
		if !ok {
			http.NotFound(w, r)
			return
		}
		w.Write(b)
	}))
	t.Cleanup(srv.Close)
	return srv
}

func dl(srv *httptest.Server, name string, b []byte) RuntimeDownload {
	h := sha256.Sum256(b)
	return RuntimeDownload{URL: srv.URL + "/" + name, Size: int64(len(b)), SHA256: hex.EncodeToString(h[:])}
}

func TestKeepRuntimeFile(t *testing.T) {
	keep := []string{"llama-server.exe", "llama-server", "ggml-cuda.dll", "cudart64_13.dll", "LICENSE-LLVM-OpenMP", "sub/libggml.so"}
	drop := []string{"llama-cli-impl.dll", "llama-bench.exe", "README.md", "ggml-rpc-server.exe"}
	for _, n := range keep {
		if !keepRuntimeFile(n) {
			t.Errorf("%s should be kept", n)
		}
	}
	for _, n := range drop {
		if keepRuntimeFile(n) {
			t.Errorf("%s should be dropped", n)
		}
	}
}

func TestFetchRuntimesDownloadsVerifiesAndFilters(t *testing.T) {
	t.Setenv("PI_HOME", t.TempDir())
	server := testZip(t, map[string]string{exeName("llama-server"): "srv", "ggml-cuda.dll": "g", "llama-cli-impl.dll": "x"})
	runtime := testZip(t, map[string]string{"cudart64_13.dll": "c", "LICENSE-x": "l"})
	srv := serve(t, map[string][]byte{"/a.zip": server, "/b.zip": runtime})

	rt := filepath.Join(t.TempDir(), "runtime", "llama-test")
	p := &Package{Runtime: RuntimeSpec{ID: "llama-test", Backends: []string{"cuda", "cpu"},
		Downloads: map[string][]RuntimeDownload{"cuda": {dl(srv, "a.zip", server), dl(srv, "b.zip", runtime)}}}}
	if err := fetchRuntimes(p, rt, nil, FetchOptions{}); err != nil {
		t.Fatal(err)
	}
	for _, f := range []string{exeName("llama-server"), "ggml-cuda.dll", "cudart64_13.dll", "LICENSE-x"} {
		if !exists(filepath.Join(rt, "cuda", f)) {
			t.Errorf("missing %s", f)
		}
	}
	if exists(filepath.Join(rt, "cuda", "llama-cli-impl.dll")) {
		t.Error("tool dll should not be extracted")
	}
	if exists(filepath.Join(rt, "cuda.installing")) {
		t.Error("temporary folder left behind")
	}
	// Second run: already installed, no download (the server is gone).
	srv.Close()
	if err := fetchRuntimes(p, rt, nil, FetchOptions{}); err != nil {
		t.Fatalf("second fetch should be a no-op: %v", err)
	}
}

func TestFetchRuntimesRejectsBadHash(t *testing.T) {
	t.Setenv("PI_HOME", t.TempDir())
	server := testZip(t, map[string]string{exeName("llama-server"): "srv"})
	srv := serve(t, map[string][]byte{"/a.zip": server})
	bad := dl(srv, "a.zip", server)
	bad.SHA256 = "00" + bad.SHA256[2:]
	rt := filepath.Join(t.TempDir(), "rt")
	p := &Package{Runtime: RuntimeSpec{ID: "x", Backends: []string{"cuda"},
		Downloads: map[string][]RuntimeDownload{"cuda": {bad}}}}
	if err := fetchRuntimes(p, rt, nil, FetchOptions{}); err == nil {
		t.Fatal("expected a sha256 error")
	}
	if exists(filepath.Join(rt, "cuda")) || exists(filepath.Join(rt, "cuda.installing")) {
		t.Error("nothing should be installed after a failed download")
	}
}

func TestFetchRuntimesCopiesLocalFirst(t *testing.T) {
	t.Setenv("PI_HOME", t.TempDir())
	other := filepath.Join(t.TempDir(), "store-rt")
	os.MkdirAll(filepath.Join(other, "cuda"), 0o755)
	os.WriteFile(filepath.Join(other, "cuda", exeName("llama-server")), []byte("srv"), 0o644)
	rt := filepath.Join(t.TempDir(), "bundle-rt")
	p := &Package{Runtime: RuntimeSpec{ID: "x", Backends: []string{"cuda"},
		Downloads: map[string][]RuntimeDownload{"cuda": {{URL: "http://127.0.0.1:1/unreachable.zip", Size: 1}}}}}
	if err := fetchRuntimes(p, rt, []string{other}, FetchOptions{}); err != nil {
		t.Fatal(err)
	}
	if !exists(filepath.Join(rt, "cuda", exeName("llama-server"))) {
		t.Error("runtime was not copied from the local store")
	}
}

func TestCompareVersions(t *testing.T) {
	cases := []struct {
		a, b string
		want int
	}{{"0.1.2", "0.1.10", -1}, {"0.2.0", "0.1.9", 1}, {"1.0.0", "1.0.0", 0}}
	for _, c := range cases {
		if got := compareVersions(c.a, c.b); (got > 0) != (c.want > 0) || (got < 0) != (c.want < 0) {
			t.Errorf("compareVersions(%s, %s) = %d, want sign of %d", c.a, c.b, got, c.want)
		}
	}
}

func TestFetchRuntimesFromFolder(t *testing.T) {
	t.Setenv("PI_HOME", t.TempDir())
	server := testZip(t, map[string]string{"llama-server.exe": "srv", exeName("llama-server"): "srv", "ggml-cuda.dll": "g"})
	from := t.TempDir()
	os.WriteFile(filepath.Join(from, "a.zip"), server, 0o644)
	d := RuntimeDownload{URL: "http://127.0.0.1:1/a.zip", Size: int64(len(server))}
	h := sha256.Sum256(server)
	d.SHA256 = hex.EncodeToString(h[:])
	rt := filepath.Join(t.TempDir(), "rt")
	p := &Package{Runtime: RuntimeSpec{ID: "x", Backends: []string{"cuda"}, Downloads: map[string][]RuntimeDownload{"cuda": {d}}}}
	if err := fetchRuntimes(p, rt, nil, FetchOptions{From: from}); err != nil {
		t.Fatal(err)
	}
	if !exists(filepath.Join(rt, "cuda", "ggml-cuda.dll")) {
		t.Error("runtime was not installed from the --from folder")
	}
	if !exists(filepath.Join(from, "a.zip")) {
		t.Error("the user's own zip must not be removed")
	}
}
