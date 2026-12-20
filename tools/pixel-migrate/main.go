// SPDX-License-Identifier: GPL-3.0-or-later
// Runs once at each end of an on-device pipe under the two debug app UIDs.
package main

import (
	"bufio"
	"encoding/gob"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

type Entry struct {
	Path, Link string
	Mode       os.FileMode
	Size, Time int64
	Attr       map[string][]byte
	Hard       bool
}
type Block struct {
	Offset int64
	Data   []byte
}

func check(err error) {
	if err != nil {
		panic(err)
	}
}
func require(ok bool, msg string) {
	if !ok {
		panic(msg)
	}
}

func attributes(path string) map[string][]byte {
	b := make([]byte, 65536)
	n, e := syscall.Listxattr(path, b)
	if errors.Is(e, syscall.ENOTSUP) {
		return nil
	}
	check(e)
	var attrs map[string][]byte
	for _, k := range strings.Split(string(b[:n]), "\x00") {
		if !strings.HasPrefix(k, "user.") {
			continue
		}
		if attrs == nil {
			attrs = make(map[string][]byte)
		}
		m, e := syscall.Getxattr(path, k, b)
		check(e)
		attrs[k] = append([]byte(nil), b[:m]...)
	}
	return attrs
}

// Do not materialize the holes in the 128 GiB APFS placeholder.
func sendFile(p string, size int64, enc *gob.Encoder, buf []byte) {
	f, e := os.Open(p)
	check(e)
	defer f.Close()
	for pos := int64(0); pos < size; {
		start, e := syscall.Seek(int(f.Fd()), pos, 3) // SEEK_DATA
		if errors.Is(e, syscall.ENXIO) {
			break
		}
		check(e)
		end, e := syscall.Seek(int(f.Fd()), start, 4)
		check(e) // SEEK_HOLE
		require(start >= pos && end > start && end <= size, "invalid extent")
		for pos = start; pos < end; {
			data := buf[:min(int64(len(buf)), end-pos)]
			_, e := f.ReadAt(data, pos)
			check(e)
			check(enc.Encode(Block{pos, data}))
			pos += int64(len(data))
		}
	}
	check(enc.Encode(Block{Offset: -1}))
}

func send() {
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	enc := gob.NewEncoder(w)
	links := map[uint64]string{}
	buf := make([]byte, 256<<10)
	for _, base := range []string{"root", "disks"} {
		check(filepath.Walk(base, func(p string, i os.FileInfo, e error) error {
			check(e)
			m := i.Mode()
			// Guest services recreate sockets and FIFOs (including iDroidInbox/.wake) at startup.
			if m&(os.ModeSocket|os.ModeNamedPipe) != 0 {
				return nil
			}
			h := Entry{Path: p, Mode: m, Size: i.Size(), Time: i.ModTime().UnixNano()}
			switch {
			case m&os.ModeSymlink != 0:
				h.Link, e = os.Readlink(p)
				check(e)
			case m.IsRegular():
				st := i.Sys().(*syscall.Stat_t)
				if st.Nlink > 1 {
					h.Link, h.Hard = links[st.Ino]
					if !h.Hard {
						links[st.Ino] = p
					}
				}
			default:
				require(i.IsDir(), "unsupported file: "+p)
			}
			if m&os.ModeSymlink == 0 && !h.Hard {
				h.Attr = attributes(p)
			}
			check(enc.Encode(h))
			if m.IsRegular() && !h.Hard {
				sendFile(p, h.Size, enc, buf)
			}
			return nil
		}))
	}
	check(enc.Encode(Entry{}))
	check(w.Flush())
}
func missing(path string) {
	_, err := os.Lstat(path)
	require(os.IsNotExist(err), "already exists or inaccessible: "+path)
}
func receive() {
	for _, p := range []string{"root", "disks", "device", "setup-by-script"} {
		missing(p)
	}
	stage, e := os.MkdirTemp(".", ".pixel-import-")
	check(e)
	defer os.RemoveAll(stage)
	r, e := os.OpenRoot(stage)
	check(e)
	defer r.Close()
	dec := gob.NewDecoder(bufio.NewReaderSize(os.Stdin, 1<<20))
	var dirs []Entry
	var total int64
	finish := func(h Entry) {
		for k, v := range h.Attr {
			require(strings.HasPrefix(k, "user."), "invalid attribute")
			check(syscall.Setxattr(filepath.Join(stage, h.Path), k, v, 0))
		}
		t := time.Unix(0, h.Time)
		check(r.Chtimes(h.Path, t, t))
		check(r.Chmod(h.Path, h.Mode.Perm()))
	}
	for {
		var h Entry
		check(dec.Decode(&h))
		p := h.Path
		if p == "" {
			break
		}
		require(filepath.IsLocal(p) && filepath.Clean(p) == p && (p == "root" || p == "disks" || strings.HasPrefix(p, "root/") || strings.HasPrefix(p, "disks/")), "invalid path")
		switch {
		case h.Hard:
			check(r.Link(h.Link, p))
		case h.Mode&os.ModeSymlink != 0:
			check(r.Symlink(h.Link, p))
		case h.Mode.IsDir():
			check(r.Mkdir(p, 0700))
			dirs = append(dirs, h)
		case h.Mode.IsRegular():
			f, e := r.OpenFile(p, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
			check(e)
			check(f.Truncate(h.Size))
			var pos int64
			for {
				var b Block
				check(dec.Decode(&b))
				if b.Offset == -1 {
					break
				}
				require(b.Offset >= pos && b.Offset <= h.Size-int64(len(b.Data)), "invalid extent")
				_, e = f.WriteAt(b.Data, b.Offset)
				check(e)
				pos = b.Offset + int64(len(b.Data))
				before := total
				total += int64(len(b.Data))
				if total>>30 != before>>30 {
					fmt.Fprintln(os.Stderr, total>>30, "GiB")
				}
			}
			check(f.Close())
			finish(h)
		default:
			panic("unsupported file")
		}
	}
	for j := len(dirs) - 1; j >= 0; j-- {
		finish(dirs[j])
	}
	for _, p := range []string{"root/sbin/launchd", "disks/disk0s1"} {
		i, e := r.Stat(p)
		check(e)
		require(i.Mode().IsRegular() && i.Size() > 0, "incomplete iOS")
	}
	for _, p := range []string{"root", "disks", "setup-by-script"} {
		missing(p)
	}
	check(os.Rename(filepath.Join(stage, "disks"), "disks"))
	if e := os.Rename(filepath.Join(stage, "root"), "root"); e != nil {
		os.Rename("disks", filepath.Join(stage, "disks"))
		check(e)
	}
	f, e := os.OpenFile("setup-by-script", os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	check(e)
	check(f.Close())
	fmt.Println("PIXEL_IMPORT_OK", total)
}
func main() {
	if len(os.Args) != 2 {
		panic("expected send or receive")
	}
	switch os.Args[1] {
	case "send":
		send()
	case "receive":
		receive()
	case "test":
		fmt.Println("READY")
	default:
		panic("unknown mode")
	}
}
