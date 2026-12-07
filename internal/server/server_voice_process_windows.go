package server

import (
	"os/exec"
	"syscall"
)

func hideVoiceWindow(cmd *exec.Cmd) { cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true} }
