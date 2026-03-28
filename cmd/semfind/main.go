package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"golang.org/x/term"
)

var socketPath = filepath.Join(os.Getenv("HOME"), ".semfind", "daemon.sock")

// ── ANSI ─────────────────────────────────────────────────────────

const (
	esc         = "\033["
	reset       = esc + "0m"
	bold        = esc + "1m"
	dim         = esc + "2m"
	italic      = esc + "3m"
	dimGray     = esc + "90m"
	green       = esc + "32m"
	yellow      = esc + "33m"
	blue        = esc + "34m"
	magenta     = esc + "35m"
	red         = esc + "31m"
	cyan        = esc + "36m"
	boldGreen   = esc + "1;32m"
	boldYellow  = esc + "1;33m"
	boldCyan    = esc + "1;36m"
	clearLine   = esc + "2K"
	cursorStart = "\r"
)

var isTTY bool

func init() {
	isTTY = term.IsTerminal(int(os.Stdout.Fd()))
}

func c(code, text string) string {
	if !isTTY {
		return text
	}
	return code + text + reset
}

func termWidth() int {
	w, _, err := term.GetSize(int(os.Stderr.Fd()))
	if err != nil || w == 0 {
		return 80
	}
	return w
}

// ── Type styling ─────────────────────────────────────────────────

type typeStyle struct {
	icon  string
	color string
}

var typeStyles = map[string]typeStyle{
	"text":  {"TXT", green},
	"image": {"IMG", yellow},
	"pdf":   {"PDF", magenta},
	"video": {"VID", blue},
	"audio": {"AUD", red},
}

func typeTag(t string) string {
	s, ok := typeStyles[t]
	if !ok {
		return t
	}
	return c(s.color, s.icon)
}

func scoreColor(score float64) string {
	s := fmt.Sprintf("%.3f", score)
	if score >= 0.7 {
		return c(boldGreen, s)
	}
	if score >= 0.5 {
		return c(yellow, s)
	}
	return c(dimGray, s)
}

// ── Progress ─────────────────────────────────────────────────────

func renderProgress(current, total int, name string) {
	if !isTTY {
		return
	}
	w := termWidth()
	pct := 0
	if total > 0 {
		pct = current * 100 / total
	}

	// Compact spinner-style: ▸ Indexing [42/100] filename.py  67%
	if len(name) > 30 {
		name = name[:27] + "..."
	}
	line := fmt.Sprintf("  %s▸%s Indexing [%d/%d] %s  %s%d%%%s",
		c(cyan, ""), "", current, total, c(dimGray, name), c(bold, ""), pct, reset)

	// Pad and overwrite
	if len(line) < w {
		line += strings.Repeat(" ", w-len(line))
	}
	fmt.Fprintf(os.Stderr, "%s%s", cursorStart, line)
}

func clearProgress() {
	if !isTTY {
		return
	}
	fmt.Fprintf(os.Stderr, "%s%s", cursorStart, clearLine)
}

// ── Protocol types ───────────────────────────────────────────────

type Request struct {
	Cmd        string   `json:"cmd"`
	Directory  string   `json:"directory,omitempty"`
	IndexDir   string   `json:"index_dir,omitempty"`
	Query      string   `json:"query,omitempty"`
	TopK       int      `json:"top_k,omitempty"`
	TypeFilter string   `json:"type_filter,omitempty"`
	Chunks     bool     `json:"chunks,omitempty"`
	Ignore     []string `json:"ignore,omitempty"`
	Reindex    bool     `json:"reindex,omitempty"`
}

type ProgressMsg struct {
	Type    string `json:"type"`
	Current int    `json:"current"`
	Total   int    `json:"total"`
	Name    string `json:"name"`
}

type Result struct {
	FilePath    string  `json:"file_path"`
	FileName    string  `json:"file_name"`
	ChunkType   string  `json:"chunk_type"`
	ChunkIndex  int     `json:"chunk_index"`
	TotalChunks int     `json:"total_chunks"`
	Preview     string  `json:"preview"`
	Score       float64 `json:"score"`
}

type Response struct {
	Type           string         `json:"type"`
	Status         string         `json:"status"`
	Message        string         `json:"message,omitempty"`
	Results        []Result       `json:"results,omitempty"`
	ElapsedMs      int            `json:"elapsed_ms,omitempty"`
	IndexedChunks  int            `json:"indexed_chunks,omitempty"`
	IndexedNew     int            `json:"indexed_new,omitempty"`
	FileTypeCounts map[string]int `json:"file_type_counts,omitempty"`
	IndexDir       string         `json:"index_dir,omitempty"`
	ElapsedS       float64        `json:"elapsed_s,omitempty"`
	Pid            int            `json:"pid,omitempty"`
}

// ── Daemon communication ─────────────────────────────────────────

func sendStreamingRequest(req Request) (*Response, error) {
	conn, err := net.DialTimeout("unix", socketPath, 2*time.Second)
	if err != nil {
		return nil, err
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(300 * time.Second))

	data, _ := json.Marshal(req)
	conn.Write(data)
	conn.(*net.UnixConn).CloseWrite()

	scanner := bufio.NewScanner(conn)
	scanner.Buffer(make([]byte, 1024*1024), 1024*1024)

	var lastResp *Response
	hadProgress := false

	for scanner.Scan() {
		line := scanner.Bytes()
		if len(line) == 0 {
			continue
		}

		var prog ProgressMsg
		if err := json.Unmarshal(line, &prog); err == nil && prog.Type == "progress" {
			hadProgress = true
			renderProgress(prog.Current, prog.Total, prog.Name)
			continue
		}

		var resp Response
		if err := json.Unmarshal(line, &resp); err == nil {
			lastResp = &resp
		}
	}

	if hadProgress {
		clearProgress()
	}

	if lastResp == nil {
		return nil, fmt.Errorf("no response from daemon")
	}
	return lastResp, nil
}

func sendRequest(req Request) (*Response, error) {
	conn, err := net.DialTimeout("unix", socketPath, 2*time.Second)
	if err != nil {
		return nil, err
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(5 * time.Second))

	data, _ := json.Marshal(req)
	conn.Write(data)
	conn.(*net.UnixConn).CloseWrite()

	buf := make([]byte, 0, 4096)
	tmp := make([]byte, 4096)
	for {
		n, err := conn.Read(tmp)
		if n > 0 {
			buf = append(buf, tmp[:n]...)
		}
		if err != nil {
			break
		}
	}

	var resp Response
	if err := json.Unmarshal(buf, &resp); err != nil {
		return nil, fmt.Errorf("invalid response: %w", err)
	}
	return &resp, nil
}

func isDaemonRunning() bool {
	resp, err := sendRequest(Request{Cmd: "ping"})
	return err == nil && resp.Status == "ok"
}

func startDaemon() bool {
	cmd := exec.Command("python3", "-c", "from semfind_pkg.daemon import start_daemon; start_daemon()")
	cmd.Start()
	for i := 0; i < 40; i++ {
		time.Sleep(100 * time.Millisecond)
		if isDaemonRunning() {
			return true
		}
	}
	return false
}

func ensureDaemon() bool {
	if isDaemonRunning() {
		return true
	}
	fmt.Fprintf(os.Stderr, "  %s\n", c(dimGray, "Starting daemon..."))
	return startDaemon()
}

func absPath(p string) string {
	if p == "" {
		p = "."
	}
	abs, _ := filepath.Abs(p)
	return abs
}

func relPath(p string) string {
	cwd, err := os.Getwd()
	if err != nil {
		return p
	}
	rel, err := filepath.Rel(cwd, p)
	if err != nil {
		return p
	}
	return rel
}

// ── Output formatting ────────────────────────────────────────────

func printSearch(resp *Response) {
	for i, r := range resp.Results {
		tag := typeTag(r.ChunkType)
		score := scoreColor(r.Score)
		fp := relPath(r.FilePath)

		chunk := ""
		if r.TotalChunks > 1 {
			chunk = c(dimGray, fmt.Sprintf("  chunk %d/%d", r.ChunkIndex+1, r.TotalChunks))
		}

		// Result line
		fmt.Printf("  %s  %s  %s%s\n", score, tag, fp, chunk)

		// Preview for text
		if r.ChunkType == "text" && r.Preview != "" {
			preview := r.Preview
			if len(preview) > 140 {
				preview = preview[:137] + "..."
			}
			preview = strings.ReplaceAll(preview, "\n", " ")
			fmt.Printf("  %s%s%s\n", dimGray, preview, reset)
		}

		// Separator between results (not after last)
		if i < len(resp.Results)-1 {
			// thin gap
		}
	}

	fmt.Printf("\n%s\n", c(dimGray, fmt.Sprintf("  %d results  %dms", len(resp.Results), resp.ElapsedMs)))
}

func printIndex(resp *Response) {
	total := 0
	parts := []string{}
	for k, v := range resp.FileTypeCounts {
		total += v
		parts = append(parts, fmt.Sprintf("%s %s", c(bold, fmt.Sprintf("%d", v)), k))
	}
	fmt.Printf("  %s Indexed %s files  %s chunks  %.1fs\n",
		c(green, "✓"), c(bold, fmt.Sprintf("%d", total)), c(dimGray, fmt.Sprintf("%d", resp.IndexedChunks)), resp.ElapsedS)
	fmt.Printf("  %s\n", c(dimGray, strings.Join(parts, "  ")))
}

func printStats(resp *Response) {
	total := 0
	for _, v := range resp.FileTypeCounts {
		total += v
	}

	fmt.Printf("\n  %s  %s\n", c(boldCyan, "semfind"), c(dimGray, resp.IndexDir))
	fmt.Printf("  %s files  %s chunks\n\n",
		c(bold, fmt.Sprintf("%d", total)),
		c(bold, fmt.Sprintf("%d", resp.IndexedChunks)))

	for k, v := range resp.FileTypeCounts {
		tag := typeTag(k)
		barLen := 0
		if total > 0 {
			barLen = v * 30 / total
		}
		if barLen < 1 {
			barLen = 1
		}
		bar := strings.Repeat("━", barLen)
		fmt.Printf("  %s  %4d  %s\n", tag, v, c(dimGray, bar))
	}
	fmt.Println()
}

func printUsage() {
	fmt.Printf(`
  %s  semantic search across every file type

  %s
    semfind "query" [dir]          search
    semfind index [dir]            build index
    semfind stats [dir]            show index info
    semfind daemon start|stop      manage daemon

  %s
    -n N        results count (default 10)
    -t TYPE     filter: text image pdf video audio
    --chunks    show chunks not files
    --reindex   force re-index

`, c(boldCyan, "semfind"), c(bold, "usage"), c(bold, "options"))
}

// ── Main ─────────────────────────────────────────────────────────

func main() {
	args := os.Args[1:]
	if len(args) == 0 {
		printUsage()
		return
	}

	var (
		query      string
		directory  string
		topK       = 10
		typeFilter string
		chunks     bool
		reindex    bool
		command    = "search"
	)

	switch args[0] {
	case "index":
		command = "index"
		args = args[1:]
	case "stats":
		command = "stats"
		args = args[1:]
	case "daemon":
		command = "daemon"
		args = args[1:]
	case "-h", "--help", "help":
		printUsage()
		return
	}

	positionals := []string{}
	for i := 0; i < len(args); i++ {
		switch args[i] {
		case "-n":
			if i+1 < len(args) {
				topK, _ = strconv.Atoi(args[i+1])
				i++
			}
		case "-t":
			if i+1 < len(args) {
				typeFilter = args[i+1]
				i++
			}
		case "--chunks":
			chunks = true
		case "--reindex":
			reindex = true
		default:
			positionals = append(positionals, args[i])
		}
	}

	// Daemon subcommand
	if command == "daemon" {
		if len(positionals) == 0 {
			fmt.Println("  usage: semfind daemon start|stop|status")
			return
		}
		switch positionals[0] {
		case "start":
			if isDaemonRunning() {
				fmt.Printf("  %s\n", c(green, "daemon already running"))
			} else if startDaemon() {
				fmt.Printf("  %s\n", c(green, "daemon started"))
			} else {
				fmt.Fprintf(os.Stderr, "  %s\n", c(red, "failed to start daemon"))
				os.Exit(1)
			}
		case "stop":
			sendRequest(Request{Cmd: "shutdown"})
			fmt.Printf("  %s\n", c(dimGray, "daemon stopped"))
		case "status":
			if isDaemonRunning() {
				fmt.Printf("  %s\n", c(green, "running"))
			} else {
				fmt.Printf("  %s\n", c(dimGray, "not running"))
			}
		}
		return
	}

	// Parse positionals
	if command == "search" {
		if len(positionals) >= 1 {
			query = positionals[0]
		}
		if len(positionals) >= 2 {
			directory = positionals[1]
		}
	} else {
		if len(positionals) >= 1 {
			directory = positionals[0]
		}
	}

	dir := absPath(directory)
	indexDir := filepath.Join(dir, ".semfind")

	if !ensureDaemon() {
		fmt.Fprintf(os.Stderr, "  %s\n", c(red, "failed to start daemon"))
		os.Exit(1)
	}

	switch command {
	case "search":
		if query == "" {
			printUsage()
			os.Exit(1)
		}
		resp, err := sendStreamingRequest(Request{
			Cmd:        "search",
			Directory:  dir,
			IndexDir:   indexDir,
			Query:      query,
			TopK:       topK,
			TypeFilter: typeFilter,
			Chunks:     chunks,
			Reindex:    reindex,
		})
		if err != nil {
			fmt.Fprintf(os.Stderr, "  %s %s\n", c(red, "error:"), err)
			os.Exit(1)
		}
		if resp.Status != "ok" {
			fmt.Fprintf(os.Stderr, "  %s %s\n", c(red, "error:"), resp.Message)
			os.Exit(1)
		}
		printSearch(resp)

	case "index":
		resp, err := sendStreamingRequest(Request{
			Cmd:       "index",
			Directory: dir,
			IndexDir:  indexDir,
			Reindex:   reindex,
		})
		if err != nil {
			fmt.Fprintf(os.Stderr, "  %s %s\n", c(red, "error:"), err)
			os.Exit(1)
		}
		if resp.Status != "ok" {
			fmt.Fprintf(os.Stderr, "  %s %s\n", c(red, "error:"), resp.Message)
			os.Exit(1)
		}
		printIndex(resp)

	case "stats":
		resp, err := sendStreamingRequest(Request{
			Cmd:      "stats",
			IndexDir: indexDir,
		})
		if err != nil {
			fmt.Fprintf(os.Stderr, "  %s %s\n", c(red, "error:"), err)
			os.Exit(1)
		}
		if resp.Status != "ok" {
			fmt.Fprintf(os.Stderr, "  %s %s\n", c(red, "error:"), resp.Message)
			os.Exit(1)
		}
		printStats(resp)
	}
}
