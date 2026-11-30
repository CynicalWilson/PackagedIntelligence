package main

import (
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"strings"
	"time"
)

func freePort() (int, error) {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return 0, err
	}
	defer l.Close()
	return l.Addr().(*net.TCPAddr).Port, nil
}

func healthy(h *HostInfo, timeout time.Duration) bool {
	c := http.Client{Timeout: timeout}
	req, _ := http.NewRequest("GET", h.BaseURL+"/health", nil)
	req.Header.Set("Authorization", "Bearer "+h.Token)
	resp, err := c.Do(req)
	if err != nil {
		return false
	}
	resp.Body.Close()
	return resp.StatusCode == 200
}

// warmUp sends one tiny request (with token probabilities, as choose() uses) so the first app request is fast.
func warmUp(h *HostInfo) {
	c := http.Client{Timeout: 60 * time.Second}
	req, _ := http.NewRequest("POST", h.BaseURL+"/completion",
		strings.NewReader(`{"prompt":"Hello","n_predict":2,"n_probs":5,"cache_prompt":false}`))
	req.Header.Set("Authorization", "Bearer "+h.Token)
	req.Header.Set("Content-Type", "application/json")
	if resp, err := c.Do(req); err == nil {
		resp.Body.Close()
	}
}

// Serve runs the host in the foreground: one llama-server child, restarted if it crashes.
func Serve() error {
	p, err := readPackage(Home())
	if err != nil {
		return errNotInstalled
	}
	if miss := missingModels(p); len(miss) > 0 && miss[0].Role == "main" {
		return fmt.Errorf("model %s is missing: run 'pi-host fetch'", miss[0].File)
	}
	unlock, err := lockFile(homePath("host.lock"), 0)
	if err != nil {
		logf("serve: another host already holds the lock; nothing to do")
		return nil
	}
	defer unlock()
	defer os.Remove(homePath("host.json"))

	job := newKillOnCloseJob() // the server dies with us, even if we are killed
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, os.Interrupt)

	failed := map[string]bool{} // backends that never became healthy; the next choice skips them
	restarts := 0
	var lastStart time.Time
	for {
		choice, notes, err := ChooseBackend(p, failed)
		if err != nil {
			return err
		}
		for _, n := range notes {
			logf("backend: %s", n)
		}
		token := randomToken()
		keyFile := homePath("token")
		if err := writeFileAtomic(keyFile, []byte(token+"\n")); err != nil {
			return err
		}
		port, err := freePort()
		if err != nil {
			return err
		}
		args := ServerArgs(p, choice, port, keyFile)
		logf("start: backend=%s (%s) port=%d args=%s", choice.Backend, choice.Reason, port, strings.Join(args, " "))
		if exists(homePath("logs", "server.log")) {
			replaceFile(homePath("logs", "server.log"), homePath("logs", "server.prev.log"))
		}
		logFile, _ := os.Create(homePath("logs", "server.log"))
		cmd := exec.Command(filepath.Join(choice.Dir, exeName("llama-server")), args...)
		cmd.Dir = choice.Dir
		cmd.Stdout, cmd.Stderr = logFile, logFile
		hideWindow(cmd)
		lastStart = time.Now()
		if err := cmd.Start(); err != nil {
			logFile.Close()
			return fmt.Errorf("starting llama-server: %w", err)
		}
		job.add(cmd.Process)
		exited := make(chan error, 1)
		go func() { exited <- cmd.Wait() }()

		h := &HostInfo{API: APIVersion, HostVersion: Version, Package: p.PackageVersion, PID: os.Getpid(),
			ServerPID: cmd.Process.Pid, BaseURL: fmt.Sprintf("http://127.0.0.1:%d", port), Port: port, Token: token,
			Backend: choice.Backend, Model: p.Server.Alias, Draft: usesDraft(args), Ctx: p.Server.Ctx,
			Parallel: p.Server.Parallel, StartedAt: time.Now().Format(time.RFC3339)}
		if choice.Device != nil {
			h.Device, h.DeviceName = choice.Device.ID, choice.Device.Name
		}
		ready := false
		deadline := time.Now().Add(5 * time.Minute)
	wait:
		for time.Now().Before(deadline) {
			select {
			case <-exited:
				break wait
			case <-stop:
				cmd.Process.Kill()
				return nil
			case <-time.After(250 * time.Millisecond):
				if healthy(h, time.Second) {
					ready = true
					break wait
				}
			}
		}
		if ready {
			warmUp(h) // first request on a fresh server compiles kernels/shaders (up to ~2 s on Vulkan)
			b, _ := json.MarshalIndent(h, "", "  ")
			if err := writeFileAtomic(homePath("host.json"), b); err != nil {
				cmd.Process.Kill()
				return err
			}
			logf("ready: %s on %s (%s), draft=%v, load %.1fs", h.BaseURL, h.Backend, h.DeviceName, h.Draft, time.Since(lastStart).Seconds())
			select {
			case err = <-exited:
			case <-stop:
				cmd.Process.Kill()
				return nil
			}
		} else {
			cmd.Process.Kill()
			err = fmt.Errorf("server did not become healthy")
		}
		logFile.Close()
		os.Remove(homePath("host.json"))
		logf("server exited: %v", err)
		if !ready && choice.Backend != "cpu" {
			logf("%s failed to start; trying the next backend", choice.Backend)
			failed[choice.Backend] = true
			continue
		}
		if time.Since(lastStart) > 10*time.Minute {
			restarts = 0
		}
		restarts++
		if restarts > 3 {
			return fmt.Errorf("llama-server keeps exiting; see %s", homePath("logs", "server.log"))
		}
		time.Sleep(time.Second)
	}
}

// Ensure makes sure the shared store is installed (from bundle if given) and the host is running,
// and returns the connection info. It is what SDKs call.
func Ensure(bundle, app string, timeout time.Duration, fetch bool) (*HostInfo, error) {
	if bundle != "" {
		if err := Install(bundle, app); err != nil {
			return nil, err
		}
	} else if app != "" && exists(homePath("package.json")) && !exists(homePath("apps", app+".json")) {
		b, _ := json.Marshal(map[string]string{"app": app, "registered_at": time.Now().Format(time.RFC3339)})
		os.MkdirAll(homePath("apps"), 0o755)
		writeFileAtomic(homePath("apps", app+".json"), b)
	}
	if h, err := readHostFile(); err == nil && healthy(h, 3*time.Second) {
		return h, nil
	}
	p, err := readPackage(Home())
	if err != nil {
		return nil, errNotInstalled
	}
	if miss := missingModels(p); len(miss) > 0 {
		if !fetch {
			return nil, fmt.Errorf("model %s is not installed (slim bundle). Download it with Python pi.connect(..., fetch=True), "+
				"C# PiClient.ConnectAsync(..., fetch: true), or 'pi-host ensure --fetch' / 'pi-host fetch'", miss[0].File)
		}
		if err := Fetch("", false, FetchOptions{}); err != nil {
			return nil, err
		}
	}
	self := homePath("bin", exeName("pi-host"))
	if !exists(self) {
		self, _ = os.Executable()
	}
	cmd, err := startDetached(func() *exec.Cmd {
		c := exec.Command(self, "serve")
		c.Dir = Home()
		return c
	})
	if err != nil {
		return nil, fmt.Errorf("starting host: %w", err)
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		if h, err := readHostFile(); err == nil && healthy(h, time.Second) {
			return h, nil
		}
		select {
		case err := <-done:
			// our serve exited: either another host won the lock (fine, keep waiting) or it failed
			if err != nil && !strings.Contains(lastLog(), "start:") {
				return nil, fmt.Errorf("host failed to start: %s", lastLog())
			}
			done = make(chan error) // never fires again
		case <-time.After(300 * time.Millisecond):
		}
	}
	return nil, fmt.Errorf("host did not become ready within %s; see %s", timeout, homePath("logs"))
}

func lastLog() string {
	b, err := os.ReadFile(homePath("logs", "host.log"))
	if err != nil {
		return ""
	}
	lines := strings.Split(strings.TrimSpace(string(b)), "\n")
	return lines[len(lines)-1]
}

// Stop ends the running host (and with it the model server).
func Stop() error {
	h, err := readHostFile()
	if err != nil {
		fmt.Println("host is not running")
		return nil
	}
	for _, pid := range []int{h.PID, h.ServerPID} {
		if pr, err := os.FindProcess(pid); err == nil {
			pr.Kill()
		}
	}
	os.Remove(homePath("host.json"))
	logf("stopped by request")
	fmt.Println("stopped")
	return nil
}

// Doctor prints what the host would do on this machine.
func Doctor(bundle string, verify bool) error {
	fmt.Println("home:     ", Home())
	var bp *Package
	if bundle != "" {
		bundle, _ = filepath.Abs(bundle)
		fmt.Println("bundle:   ", bundle)
		var err error
		if bp, err = readPackage(bundle); err != nil {
			fmt.Println("           NOT A BUNDLE: no readable package.json:", err)
		} else {
			checkBundle(bundle, bp, verify)
		}
	}
	p, err := readPackage(Home())
	rt := homePath("runtime")
	if err != nil {
		fmt.Println("store:     not installed yet (the first connect installs it from the app's bundle)")
		if bp == nil {
			fmt.Println("hint:      run 'pi-host doctor --bundle <your pi folder>' to check a bundle and list the GPUs it would use")
			return nil
		}
		p, rt = bp, filepath.Join(bundle, "runtime")
	} else {
		fmt.Println("store:    ", p.PackageVersion, "runtime", p.Runtime.ID, p.Runtime.Backends)
		for _, m := range p.Models {
			state := "ok"
			if fileSize(homePath("models", m.File)) != m.Size {
				state = "MISSING"
			}
			fmt.Printf("model:     %-8s %s (%.2f GB) %s\n", m.Role, m.File, float64(m.Size)/1e9, state)
		}
	}
	fmt.Println("devices:   (from", filepath.Join(rt, p.Runtime.ID)+")")
	for _, b := range p.Runtime.Backends {
		exe := filepath.Join(rt, p.Runtime.ID, b, exeName("llama-server"))
		if !exists(exe) {
			fmt.Printf("backend:   %-7s not installed\n", b)
			continue
		}
		devs, derr := listDevices(exe)
		if derr != nil {
			fmt.Printf("backend:   %-7s ERROR listing devices: %v\n", b, derr)
			continue
		}
		fmt.Printf("backend:   %-7s %d device(s)\n", b, len(devs))
		for _, d := range devs {
			fmt.Printf("             %s %s: %d of %d MiB free\n", d.ID, d.Name, d.FreeMiB, d.TotalMiB)
		}
	}
	c, notes, err := chooseIn(p, filepath.Join(rt, p.Runtime.ID), nil)
	for _, n := range notes {
		fmt.Println("note:     ", n)
	}
	if err != nil {
		fmt.Println("choice:    ERROR", err)
	} else {
		fmt.Printf("choice:    %s (%s)\n", c.Backend, c.Reason)
		fmt.Println("args:     ", strings.Join(ServerArgs(p, c, 0, "<token-file>"), " "))
	}
	apps, _ := filepath.Glob(homePath("apps", "*.json"))
	fmt.Println("apps:     ", len(apps), "registered")
	if h, err := readHostFile(); err == nil {
		fmt.Printf("running:   %s backend=%s healthy=%v\n", h.BaseURL, h.Backend, healthy(h, 2*time.Second))
	} else {
		fmt.Println("running:   no")
	}
	fmt.Println("logs:     ", homePath("logs"))
	return nil
}

// checkBundle reports what a bundle contains: pi-host, runtimes and models (size; sha256 with verify).
func checkBundle(dir string, p *Package, verify bool) {
	fmt.Println("           package", p.PackageVersion, "runtime", p.Runtime.ID, p.Runtime.Backends)
	if !exists(filepath.Join(dir, exeName("pi-host"))) {
		fmt.Println("           pi-host.exe MISSING")
	}
	for _, b := range p.Runtime.Backends {
		state := "ok"
		if !exists(filepath.Join(dir, "runtime", p.Runtime.ID, b, exeName("llama-server"))) {
			state = "MISSING"
		}
		fmt.Printf("           runtime %-7s %s\n", b, state)
	}
	for _, m := range p.Models {
		f := filepath.Join(dir, "models", m.File)
		state := "ok (size)"
		switch sz := fileSize(f); {
		case sz < 0:
			state = "not in bundle (slim: the SDK's fetch option or 'pi-host fetch --bundle DIR --to-bundle' downloads it)"
		case sz != m.Size:
			state = fmt.Sprintf("WRONG SIZE %d, expected %d", sz, m.Size)
		case verify:
			if got, err := fileSHA256(f); err != nil || got != m.SHA256 {
				state = "SHA256 MISMATCH"
			} else {
				state = "ok (sha256 verified)"
			}
		}
		fmt.Printf("           model %-6s %s (%.2f GB) %s\n", m.Role, m.File, float64(m.Size)/1e9, state)
	}
}
