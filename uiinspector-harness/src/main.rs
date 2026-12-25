//! Minimal headless harness: attach Android-UIInspector's JVMTI probe to a
//! debuggable app on the connected device/emulator and dump the snapshot.
//! Usage: uiinspector-harness <out_dir> [package]

use inspector_adb::{list_devices, list_processes, ConnectionMode, InspectorSession};
use inspector_protocol::UiNode;
use std::path::PathBuf;
use std::process::exit;

fn count_nodes(node: &UiNode) -> usize {
    1 + node.children.iter().map(count_nodes).sum::<usize>()
}

fn collect_texts(node: &UiNode, out: &mut Vec<String>) {
    if let Some(t) = &node.text_preview {
        if !t.trim().is_empty() {
            out.push(format!("{}: {}", node.simple_name, t));
        }
    }
    for c in &node.children {
        collect_texts(c, out);
    }
}

fn main() {
    let mut args = std::env::args().skip(1);
    let out_dir = PathBuf::from(args.next().unwrap_or_else(|| "out".into()));
    let pkg = args.next().unwrap_or_else(|| "com.example.inspectordemo".into());
    std::fs::create_dir_all(&out_dir).expect("create out dir");

    let devices = list_devices().expect("list_devices failed");
    let dev = devices
        .iter()
        .find(|d| d.is_online())
        .expect("no online device")
        .clone();
    println!(
        "device serial={} model={} abi={} sdk={}",
        dev.serial, dev.model, dev.abi, dev.sdk_int
    );

    // The app process may take a moment to appear as debuggable after launch.
    let mut target = None;
    for attempt in 1..=15 {
        let procs = list_processes(&dev.serial).expect("list_processes failed");
        if let Some(p) = procs
            .into_iter()
            .find(|p| p.package_name == pkg && p.debuggable)
        {
            target = Some(p);
            break;
        }
        println!("attempt {attempt}: debuggable {pkg} not listed yet");
        std::thread::sleep(std::time::Duration::from_secs(2));
    }
    let target = target.unwrap_or_else(|| panic!("debuggable process {pkg} not running"));
    println!("target {} pid={}", target.package_name, target.pid);

    let (session, _rx) = InspectorSession::connect_auto(&dev, &target).expect("connect_auto");
    println!("connection mode = {:?}", session.mode());
    if *session.mode() != ConnectionMode::AgentAttached {
        eprintln!("FAIL: expected AgentAttached");
        exit(2);
    }

    let t0 = std::time::Instant::now();
    let (snap, shot) = session.fetch_snapshot().expect("fetch_snapshot");
    let snap_ms = t0.elapsed().as_secs_f64() * 1000.0;
    let node_count: usize = snap.windows.iter().map(|w| count_nodes(&w.root)).sum();
    let is_jpeg = shot.starts_with(&[0xFF, 0xD8]);
    let is_png = shot.starts_with(&[0x89, b'P', b'N', b'G']);
    println!(
        "snapshot package={} pid={} screen={}x{} density={} windows={} nodes={} shot_bytes={} jpeg={} png={} fetch_ms={:.1}",
        snap.package_name,
        snap.pid,
        snap.screen_width,
        snap.screen_height,
        snap.density,
        snap.windows.len(),
        node_count,
        shot.len(),
        is_jpeg,
        is_png,
        snap_ms
    );
    for w in &snap.windows {
        println!("window kind={:?} title={:?} nodes={}", w.kind, w.title, count_nodes(&w.root));
    }
    let mut texts = Vec::new();
    for w in &snap.windows {
        collect_texts(&w.root, &mut texts);
    }
    println!("text nodes ({}):", texts.len());
    for t in texts.iter().take(40) {
        println!("  {t}");
    }

    // On-demand node properties for the first node that has any.
    let first_id = snap.windows.first().map(|w| w.root.node_id);
    if let Some(id) = first_id {
        match session.fetch_node_properties(id) {
            Ok(props) => println!("node {id} properties: {} entries", props.len()),
            Err(e) => println!("node {id} properties error: {e}"),
        }
    }

    std::fs::write(
        out_dir.join("snapshot.json"),
        serde_json::to_string_pretty(&snap).expect("serialize snapshot"),
    )
    .expect("write snapshot.json");
    let shot_name = if is_png { "inspector-shot.png" } else { "inspector-shot.jpg" };
    std::fs::write(out_dir.join(shot_name), &shot).expect("write screenshot");

    let summary = serde_json::json!({
        "device_serial": dev.serial,
        "model": dev.model,
        "abi": dev.abi,
        "sdk_int": dev.sdk_int,
        "package": snap.package_name,
        "pid": snap.pid,
        "screen": [snap.screen_width, snap.screen_height],
        "density": snap.density,
        "windows": snap.windows.len(),
        "nodes": node_count,
        "screenshot_bytes": shot.len(),
        "screenshot_is_jpeg": is_jpeg,
        "screenshot_is_png": is_png,
        "fetch_snapshot_ms": snap_ms,
        "text_nodes": texts,
    });
    std::fs::write(
        out_dir.join("summary.json"),
        serde_json::to_string_pretty(&summary).unwrap(),
    )
    .expect("write summary.json");

    if snap.windows.is_empty() || node_count == 0 || !(is_jpeg || is_png) {
        eprintln!("FAIL: empty snapshot or invalid screenshot");
        exit(3);
    }
    println!("UIINSPECTOR_TRIAL_PASS");
}
