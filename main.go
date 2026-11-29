package main

import (
	"errors"
	"flag"
	"fmt"
	"os"

	"tinygpt/internal/cli"
)

func main() {
	if err := cli.Run(os.Args[1:]); err != nil && !errors.Is(err, flag.ErrHelp) {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}
