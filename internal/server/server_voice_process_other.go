//go:build !windows

package server

import "os/exec"

func hideVoiceWindow(cmd *exec.Cmd) {}
