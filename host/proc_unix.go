//go:build !windows

package main

import (
	"fmt"
	"os"
	"os/exec"
	"syscall"
	"time"
)

func hideWindow(cmd *exec.Cmd) {}

func startDetached(cmd func() *exec.Cmd) (*exec.Cmd, error) {
	c := cmd()
	c.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
	return c, c.Start()
}

func lockFile(path string, timeout time.Duration) (func(), error) {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return nil, err
	}
	deadline := time.Now().Add(timeout)
	for {
		if err := syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); err == nil {
			return func() { f.Close() }, nil
		}
		if time.Now().After(deadline) {
			f.Close()
			return nil, fmt.Errorf("%s is locked", path)
		}
		time.Sleep(200 * time.Millisecond)
	}
}

func replaceFile(src, dst string) error { return os.Rename(src, dst) }

type killJob struct{}

func newKillOnCloseJob() *killJob    { return &killJob{} }
func (j *killJob) add(p *os.Process) {}
