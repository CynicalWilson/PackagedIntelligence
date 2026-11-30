// pi-host: installs, starts and supervises the shared PackagedIntelligence model host
// (a pinned llama-server running Gemma 4 E2B on 127.0.0.1) so that many apps can share one model.
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"time"
)

// Version of pi-host and of the package format it understands.
const Version = "0.1.3"

// APIVersion is the app-facing contract version written to host.json.
const APIVersion = 1

func usage() {
	fmt.Fprint(os.Stderr, `pi-host `+Version+` - shared local model host for PackagedIntelligence

Usage:
  pi-host ensure   [--bundle DIR] [--app ID] [--fetch] [--timeout S] install from bundle if needed, start host, print host.json
  pi-host install  --bundle DIR [--app ID]                         copy runtime/models from an app bundle into the shared store
  pi-host fetch    [--bundle DIR] [--to-bundle] [--from DIR] [--cuda]   download missing models (and the CUDA runtime if the bundle left it out)
  pi-host serve                                                    run the host in the foreground (normally started by ensure)
  pi-host status   [--show-token]                                  print host.json (token hidden) and health
  pi-host stop                                                     stop the running host
  pi-host doctor   [--bundle DIR] [--verify]                       check store and bundle, list devices, show the backend that would be chosen
  pi-host uninstall --app ID [--purge]                             unregister an app; --purge removes models/runtime if no app is left
  pi-host version

Environment:
  PI_HOME      shared store (default %LOCALAPPDATA%\PackagedIntelligence)
  PI_BACKEND   force backend: auto | cuda | vulkan | cpu
`)
}

func main() {
	if len(os.Args) < 2 {
		usage()
		os.Exit(2)
	}
	cmd, args := os.Args[1], os.Args[2:]
	var err error
	switch cmd {
	case "ensure":
		err = cmdEnsure(args)
	case "install":
		err = cmdInstall(args)
	case "fetch":
		err = cmdFetch(args)
	case "serve":
		err = cmdServe(args)
	case "status":
		err = cmdStatus(args)
	case "stop":
		err = cmdStop()
	case "doctor":
		err = cmdDoctor(args)
	case "uninstall":
		err = cmdUninstall(args)
	case "version", "--version", "-v":
		fmt.Println(Version)
	case "help", "--help", "-h":
		usage()
	default:
		usage()
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "pi-host:", err)
		os.Exit(1)
	}
}

func cmdEnsure(args []string) error {
	fs := flag.NewFlagSet("ensure", flag.ExitOnError)
	bundle := fs.String("bundle", "", "app bundle directory (contains package.json)")
	app := fs.String("app", "", "app id to register")
	timeout := fs.Int("timeout", 180, "seconds to wait for the model to load")
	fetch := fs.Bool("fetch", false, "download missing models instead of failing")
	fs.Parse(args)
	h, err := Ensure(*bundle, *app, time.Duration(*timeout)*time.Second, *fetch)
	if err != nil {
		return err
	}
	return printJSON(h)
}

func cmdInstall(args []string) error {
	fs := flag.NewFlagSet("install", flag.ExitOnError)
	bundle := fs.String("bundle", "", "app bundle directory (contains package.json)")
	app := fs.String("app", "", "app id to register")
	fs.Parse(args)
	if *bundle == "" {
		return fmt.Errorf("install needs --bundle")
	}
	return Install(*bundle, *app)
}

func cmdFetch(args []string) error {
	fs := flag.NewFlagSet("fetch", flag.ExitOnError)
	bundle := fs.String("bundle", "", "read the manifest from this bundle instead of the shared store")
	toBundle := fs.Bool("to-bundle", false, "save into the bundle instead of the shared store (makes a slim bundle full)")
	from := fs.String("from", "", "folder with files you downloaded yourself (model .gguf files, llama.cpp release zips); used before any download")
	cuda := fs.Bool("cuda", false, "get the CUDA runtime even if this PC has no NVIDIA GPU (building a bundle for other PCs)")
	fs.Parse(args)
	return Fetch(*bundle, *toBundle, FetchOptions{From: *from, ForceCUDA: *cuda})
}

func cmdServe(args []string) error {
	fs := flag.NewFlagSet("serve", flag.ExitOnError)
	fs.Parse(args)
	return Serve()
}

func cmdStatus(args []string) error {
	fs := flag.NewFlagSet("status", flag.ExitOnError)
	show := fs.Bool("show-token", false, "print the access token instead of hiding it")
	fs.Parse(args)
	h, err := readHostFile()
	if err != nil {
		return fmt.Errorf("host not running (%v)", err)
	}
	ok := healthy(h, 2*time.Second)
	if !*show {
		h.Token = "(hidden; --show-token prints it)"
	}
	st := map[string]any{"host": h, "healthy": ok}
	return printJSON(st)
}

func cmdStop() error {
	return Stop()
}

func cmdDoctor(args []string) error {
	fs := flag.NewFlagSet("doctor", flag.ExitOnError)
	bundle := fs.String("bundle", "", "also check this app bundle, and use its runtime to list devices if nothing is installed yet")
	verify := fs.Bool("verify", false, "check the bundle's model files against their sha256 (reads 3.4 GB)")
	fs.Parse(args)
	return Doctor(*bundle, *verify)
}

func cmdUninstall(args []string) error {
	fs := flag.NewFlagSet("uninstall", flag.ExitOnError)
	app := fs.String("app", "", "app id")
	purge := fs.Bool("purge", false, "remove models and runtime when no app is registered any more")
	fs.Parse(args)
	if *app == "" {
		return fmt.Errorf("uninstall needs --app")
	}
	return Uninstall(*app, *purge)
}

func printJSON(v any) error {
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	return enc.Encode(v)
}
