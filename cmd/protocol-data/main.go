// Encoding fixtures only, not a tool server or training answer lookup.
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

func main() {
	if err := generate(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
func generate() error {
	dir := "data/protocol"
	if err := os.MkdirAll(dir, 0755); err != nil {
		return err
	}
	meta := map[string]any{"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientInfo": map[string]string{"name": "TinyGPT_Go", "version": "0.1.0"}, "io.modelcontextprotocol/clientCapabilities": map[string]any{}}
	request := func(id int, method string, params map[string]any) map[string]any {
		params["_meta"] = meta
		return map[string]any{"jsonrpc": "2.0", "id": id, "method": method, "params": params}
	}
	response := func(id int, result map[string]any) map[string]any {
		result["resultType"] = "complete"
		return map[string]any{"jsonrpc": "2.0", "id": id, "result": result}
	}
	objects := map[string]any{
		"mcp-discover.json":      request(1, "server/discover", map[string]any{}),
		"mcp-tools-list.json":    request(2, "tools/list", map[string]any{}),
		"mcp-tools-result.json":  response(2, map[string]any{"tools": []any{map[string]any{"name": "Calculator_Add_v1", "description": "Add two numbers", "inputSchema": map[string]any{"type": "object", "properties": map[string]any{"a": map[string]string{"type": "number"}, "b": map[string]string{"type": "number"}}, "required": []string{"a", "b"}, "additionalProperties": false}}, map[string]any{"name": "Echo_Text_v2", "description": "Echo a JSON object", "inputSchema": map[string]any{"type": "object", "additionalProperties": true}}}}),
		"mcp-tools-call.json":    request(3, "tools/call", map[string]any{"name": "Calculator_Add_v1", "arguments": map[string]int{"a": 1, "b": 2}}),
		"mcp-call-result.json":   response(3, map[string]any{"content": []any{map[string]string{"type": "text", "text": "3"}}, "isError": false}),
		"mcp-escaped-call.json":  request(4, "tools/call", map[string]any{"name": "Echo_Text_v2", "arguments": map[string]any{"path": `D:\workspaces\A_b-v1.json`, "URL": "https://example.test/v1?a=A_Z&b=2#part", "text": "Hello\n\t\"quoted\"\\\r\n上海 𠮷🙂", "nested": map[string]any{"Array": []any{true, false, nil, 1.25, "AaZz"}}}}),
		"mcp-tool-error.json":    response(4, map[string]any{"content": []any{map[string]string{"type": "text", "text": "Input is unavailable"}}, "isError": true}),
		"legacy-tools-list.json": map[string]any{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": map[string]any{}},
	}
	for name, obj := range objects {
		data, err := json.MarshalIndent(obj, "", "\t")
		if err != nil {
			return err
		}
		text := strings.ReplaceAll(string(data), "\n", "\r\n") + "\r\n"
		if err = os.WriteFile(filepath.Join(dir, name), []byte(text), 0644); err != nil {
			return err
		}
	}
	var ascii strings.Builder
	for r := rune(32); r <= 126; r++ {
		ascii.WriteRune(r)
	}
	ascii.WriteString("\t\r\n")
	if err := os.WriteFile(filepath.Join(dir, "ascii-all.txt"), []byte(ascii.String()), 0644); err != nil {
		return err
	}
	// Literal JSON escapes remain escaped; no parser/reserializer is used by codec.
	literal := `{"Upper":"ABC","Lower":"xyz","escaped":"quote=\" slash=\/ backslash=\\ newline=\n tab=\t unicode=\u4f60\u597d","nested":[{"a":1},true,null]}` + "\r\n"
	if err := os.WriteFile(filepath.Join(dir, "literal-escapes.json"), []byte(literal), 0644); err != nil {
		return err
	}
	fmt.Printf("generated %d protocol/ASCII fixtures\n", len(objects)+2)
	return nil
}
