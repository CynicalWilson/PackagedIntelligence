//go:build windows

package main

import (
	"fmt"
	"os"
	"os/exec"
	"syscall"
	"time"
	"unsafe"
)

const (
	createNoWindow         = 0x08000000
	detachedProcess        = 0x00000008
	createNewProcessGroup  = 0x00000200
	createBreakawayFromJob = 0x01000000
)

var (
	kernel32                     = syscall.NewLazyDLL("kernel32.dll")
	procCreateJobObjectW         = kernel32.NewProc("CreateJobObjectW")
	procSetInformationJobObject  = kernel32.NewProc("SetInformationJobObject")
	procAssignProcessToJobObject = kernel32.NewProc("AssignProcessToJobObject")
)

func hideWindow(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
}

// startDetached starts a process that outlives the caller and leaves the caller's job object
// (game launchers often kill everything in their job when the game exits).
func startDetached(cmd func() *exec.Cmd) (*exec.Cmd, error) {
	c := cmd()
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true,
		CreationFlags: detachedProcess | createNewProcessGroup | createBreakawayFromJob}
	if err := c.Start(); err == nil {
		return c, nil
	}
	c = cmd() // the caller's job does not allow breakaway
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: detachedProcess | createNewProcessGroup}
	return c, c.Start()
}

// lockFile opens path with no sharing, which Windows releases automatically when the process dies.
func lockFile(path string, timeout time.Duration) (func(), error) {
	p, err := syscall.UTF16PtrFromString(path)
	if err != nil {
		return nil, err
	}
	deadline := time.Now().Add(timeout)
	for {
		h, err := syscall.CreateFile(p, syscall.GENERIC_READ|syscall.GENERIC_WRITE, 0, nil,
			syscall.OPEN_ALWAYS, syscall.FILE_ATTRIBUTE_NORMAL, 0)
		if err == nil {
			return func() { syscall.CloseHandle(h) }, nil
		}
		if time.Now().After(deadline) {
			return nil, fmt.Errorf("%s is locked: %w", path, err)
		}
		time.Sleep(200 * time.Millisecond)
	}
}

func replaceFile(src, dst string) error { return os.Rename(src, dst) } // MoveFileEx(REPLACE_EXISTING)

type ioCounters struct{ a, b, c, d, e, f uint64 }

type basicLimit struct {
	PerProcessUserTimeLimit int64
	PerJobUserTimeLimit     int64
	LimitFlags              uint32
	MinimumWorkingSetSize   uintptr
	MaximumWorkingSetSize   uintptr
	ActiveProcessLimit      uint32
	Affinity                uintptr
	PriorityClass           uint32
	SchedulingClass         uint32
}

type extendedLimit struct {
	Basic                 basicLimit
	Io                    ioCounters
	ProcessMemoryLimit    uintptr
	JobMemoryLimit        uintptr
	PeakProcessMemoryUsed uintptr
	PeakJobMemoryUsed     uintptr
}

type killJob struct{ h uintptr }

// newKillOnCloseJob: processes added to the job are killed when the host exits for any reason.
func newKillOnCloseJob() *killJob {
	h, _, _ := procCreateJobObjectW.Call(0, 0)
	if h == 0 {
		return &killJob{}
	}
	var info extendedLimit
	info.Basic.LimitFlags = 0x2000 // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
	procSetInformationJobObject.Call(h, 9, uintptr(unsafe.Pointer(&info)), unsafe.Sizeof(info))
	return &killJob{h: h}
}

func (j *killJob) add(p *os.Process) {
	if j.h == 0 {
		return
	}
	ph, err := syscall.OpenProcess(0x0100|0x0001, false, uint32(p.Pid)) // SET_QUOTA | TERMINATE
	if err != nil {
		return
	}
	defer syscall.CloseHandle(ph)
	procAssignProcessToJobObject.Call(j.h, uintptr(ph))
}
