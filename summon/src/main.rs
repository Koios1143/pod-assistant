//! pod-summon：叫出 Pod 的那一刻拍下桌面情境，以 JSON 物件印到 stdout（design.md §5、schema/recipe.md §3）。
//!
//! Wayland 下 Pod 一拿到焦點，前景視窗就變成 Pod 自己，所以 UI 在顯示之前先執行這個程式。
//! key 是 recipe 的情境來源名稱：window.class、window.title、window.cwd、selection.text、selection.file、
//! clipboard.text、clipboard.file。拿不到的就不出現；任何一步失敗都不影響其他步驟，程式一律 exit 0。
//! 內容只交給本機的 daemon；剪貼簿裡的圖片等二進位內容不讀。

use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use serde_json::{Map, Value};

/// wl-paste 在來源程式沒回應時會卡住；每個外部指令最多等這麼久
const TIMEOUT: Duration = Duration::from_millis(400);
/// 文字最多保留的字元數（daemon 送進模型時還會再截短）
const TEXT_CHARS: usize = 4000;
/// 一次讀取的上限，避免剪貼簿裡的大量文字
const READ_BYTES: usize = 64 * 1024;
const SHELLS: &[&str] = &["zsh", "bash", "fish", "sh", "dash", "nu", "xonsh"];

fn run(args: &[&str]) -> Option<String> {
    let mut child = Command::new(args[0])
        .args(&args[1..])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    let mut out = child.stdout.take()?;
    let reader = thread::spawn(move || {
        let mut buf = Vec::new();
        let _ = out.by_ref().take(READ_BYTES as u64).read_to_end(&mut buf);
        buf
    });
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(status)) if status.success() => break,
            Ok(Some(_)) => return None,
            Ok(None) if start.elapsed() < TIMEOUT => thread::sleep(Duration::from_millis(5)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
    String::from_utf8(reader.join().ok()?).ok()
}

fn clip(text: &str) -> Option<String> {
    let t = text.trim();
    if t.is_empty() {
        return None;
    }
    Some(t.chars().take(TEXT_CHARS).collect())
}

/// 一行、指向存在的檔案或目錄的文字（含 file:// URI）就是路徑
fn as_path(text: &str, home: &Path) -> Option<PathBuf> {
    let t = text.trim();
    if t.is_empty() || t.contains('\n') {
        return None;
    }
    let p = if let Some(rest) = t.strip_prefix("file://") {
        PathBuf::from(percent_decode(rest))
    } else if let Some(rest) = t.strip_prefix("~/") {
        home.join(rest)
    } else {
        PathBuf::from(t)
    };
    (p.is_absolute() && p.exists()).then_some(p)
}

fn percent_decode(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' && i + 2 < b.len() {
            if let Some(v) = std::str::from_utf8(&b[i + 1..i + 3]).ok().and_then(|h| u8::from_str_radix(h, 16).ok()) {
                out.push(v);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn text_and_file(ctx: &mut Map<String, Value>, prefix: &str, text: Option<String>, home: &Path) {
    let Some(text) = text else { return };
    if let Some(p) = as_path(&text, home) {
        ctx.insert(format!("{prefix}.file"), Value::from(p.to_string_lossy().into_owned()));
    }
    if let Some(t) = clip(&text) {
        ctx.insert(format!("{prefix}.text"), Value::from(t));
    }
}

fn clipboard(ctx: &mut Map<String, Value>, home: &Path) {
    let Some(types) = run(&["wl-paste", "--list-types"]) else { return };
    let types: Vec<&str> = types.lines().collect();
    if types.contains(&"text/uri-list") {
        // 檔案管理員複製的檔案：取第一個存在的
        if let Some(list) = run(&["wl-paste", "--no-newline", "--type", "text/uri-list"]) {
            if let Some(p) = list.lines().filter(|l| !l.starts_with('#')).find_map(|l| as_path(l, home)) {
                ctx.insert("clipboard.file".into(), Value::from(p.to_string_lossy().into_owned()));
            }
        }
    }
    if types.iter().any(|t| t.starts_with("text/plain") || *t == "UTF8_STRING" || *t == "STRING") {
        text_and_file(ctx, "clipboard", run(&["wl-paste", "--no-newline", "--type", "text"]), home);
    }
}

fn children(pid: u32) -> Vec<u32> {
    let mut out = Vec::new();
    if let Ok(tasks) = std::fs::read_dir(format!("/proc/{pid}/task")) {
        for t in tasks.flatten() {
            if let Ok(s) = std::fs::read_to_string(t.path().join("children")) {
                out.extend(s.split_whitespace().filter_map(|x| x.parse::<u32>().ok()));
            }
        }
    }
    out
}

fn start_time(pid: u32) -> u64 {
    // /proc/<pid>/stat 的第 22 欄；comm 可能有空白，從最後一個 ')' 之後數
    std::fs::read_to_string(format!("/proc/{pid}/stat"))
        .ok()
        .and_then(|s| s.rsplit_once(')').and_then(|(_, rest)| rest.split_whitespace().nth(19).and_then(|v| v.parse().ok())))
        .unwrap_or(0)
}

/// 終端機視窗：最近啟動的那個 shell 子行程的 cwd（多個分頁時通常是剛用的那個；不保證）
fn terminal_cwd(pid: u32) -> Option<String> {
    let mut shells: Vec<u32> = Vec::new();
    let mut stack = children(pid);
    let mut seen = 0;
    while let Some(p) = stack.pop() {
        seen += 1;
        if seen > 256 {
            break;
        }
        let comm = std::fs::read_to_string(format!("/proc/{p}/comm")).unwrap_or_default();
        if SHELLS.contains(&comm.trim()) {
            shells.push(p);
        } else {
            stack.extend(children(p));
        }
    }
    let shell = shells.into_iter().max_by_key(|p| start_time(*p))?;
    let cwd = std::fs::read_link(format!("/proc/{shell}/cwd")).ok()?;
    Some(cwd.to_string_lossy().into_owned())
}

fn window(ctx: &mut Map<String, Value>) {
    let Some(raw) = run(&["hyprctl", "activewindow", "-j"]) else { return };
    let Ok(Value::Object(w)) = serde_json::from_str::<Value>(&raw) else { return };
    for (key, field) in [("window.class", "class"), ("window.title", "title")] {
        if let Some(v) = w.get(field).and_then(Value::as_str).and_then(clip) {
            ctx.insert(key.into(), Value::from(v));
        }
    }
    if let Some(pid) = w.get("pid").and_then(Value::as_u64) {
        if let Some(cwd) = terminal_cwd(pid as u32) {
            ctx.insert("window.cwd".into(), Value::from(cwd));
        }
    }
}

fn main() {
    let home = PathBuf::from(std::env::var_os("HOME").unwrap_or_default());
    let mut ctx = Map::new();
    window(&mut ctx);
    text_and_file(&mut ctx, "selection", run(&["wl-paste", "--primary", "--no-newline", "--type", "text"]), &home);
    clipboard(&mut ctx, &home);
    println!("{}", Value::Object(ctx));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_must_exist_and_be_one_line() {
        let home = PathBuf::from("/");
        assert_eq!(as_path("/etc/hostname", &home), Some(PathBuf::from("/etc/hostname")).filter(|p| p.exists()));
        assert_eq!(as_path("/no/such/file", &home), None);
        assert_eq!(as_path("/etc\n/usr", &home), None);
        assert_eq!(as_path("relative/path", &home), None);
    }

    #[test]
    fn file_uris_are_decoded() {
        assert_eq!(percent_decode("/tmp/a%20b.svg"), "/tmp/a b.svg");
        assert_eq!(percent_decode("/tmp/100%"), "/tmp/100%");
        assert_eq!(percent_decode("/tmp/%E4%B8%AD.txt"), "/tmp/中.txt");
        assert_eq!(percent_decode("/tmp/%中文"), "/tmp/%中文");
    }

    #[test]
    fn text_is_trimmed_and_capped() {
        assert_eq!(clip("  hi \n"), Some("hi".into()));
        assert_eq!(clip("   "), None);
        assert_eq!(clip(&"字".repeat(TEXT_CHARS + 10)).unwrap().chars().count(), TEXT_CHARS);
    }

    #[test]
    fn missing_programs_and_timeouts_give_none() {
        assert_eq!(run(&["/nonexistent-program"]), None);
        assert_eq!(run(&["sleep", "5"]), None);
        assert_eq!(run(&["echo", "ok"]).as_deref(), Some("ok\n"));
    }

    #[test]
    fn terminal_cwd_is_the_newest_shell_child() {
        let mut older = Command::new("sh").args(["-c", "sleep 3; true"]).current_dir("/").spawn().unwrap();
        thread::sleep(Duration::from_millis(20));
        let mut newer = Command::new("sh").args(["-c", "sleep 3; true"]).current_dir("/tmp").spawn().unwrap();
        thread::sleep(Duration::from_millis(50));
        let got = terminal_cwd(std::process::id());
        let _ = (older.kill(), newer.kill(), older.wait(), newer.wait());
        assert_eq!(got.as_deref(), Some("/tmp"));
    }
}
