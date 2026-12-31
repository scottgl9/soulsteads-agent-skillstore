use super::*;

fn project(
    source: &impl Source,
    method: &str,
    params: &Map<String, Value>,
) -> Result<Value, CallError> {
    super::project(source, method, params, &mut ExactFrontmatter::new())
}
use crate::package::File;

const CORE: &[u8] = b"---\nname: scalar-types\ndescription: YAML scalar fixture.\nmetadata: {on: yes, quoted: \"off\", date: 2026-01-01, pinned: \"012\"}\nexample: [true, false, null, 012, 0o12, 0x12, 1e2]\n---\nFixture instructions.\n";

struct Fixture {
    files: Tree,
    reviewed: bool,
}
impl Source for Fixture {
    fn release(&self, _: &str, _: &str) -> Result<Value, CallError> {
        Ok(
            json!({"status":if self.reviewed {"reviewed"} else {"withdrawn"},"digest":package::tree_digest(&self.files)}),
        )
    }
    fn package(&self, _: &str, _: &str) -> Result<Vec<u8>, CallError> {
        package::pack(&self.files).map_err(|_| CallError::Unavailable)
    }
    fn list(&self) -> Result<Vec<Value>, CallError> {
        Ok(vec![
            json!({"name":"scalar-types","latest_reviewed":"1.0.0",
                "versions":[{"version":"1.0.0","status":"reviewed"}]}),
        ])
    }
}

fn select(uri: &str) -> Map<String, Value> {
    Map::from_iter([("uri".into(), Value::String(uri.into()))])
}

fn integer(text: &str) -> Result<Value, ()> {
    super::integer(text)?.to_json()
}

fn scalar(text: String, style: TScalarStyle, tag: Option<&Tag>) -> Result<Value, ()> {
    super::scalar(text, style, tag)?.to_json()
}

fn core_frontmatter(data: &[u8]) -> Result<Value, ()> {
    super::core_frontmatter(data)?.to_json()
}

#[test]
fn core_integer_bounds_are_exact_and_never_round_or_stringify() {
    assert_eq!(
        integer("18_446_744_073_709_551_615").unwrap(),
        json!(u64::MAX)
    );
    assert_eq!(
        integer("-9_223_372_036_854_775_808").unwrap(),
        json!(i64::MIN)
    );
    assert!(integer("18446744073709551616").is_err());
    assert!(integer("-9223372036854775809").is_err());
    assert_eq!(integer("١_٢٣٤").unwrap(), json!(1234));
    assert_eq!(integer("0x١f ").unwrap(), json!(31));
    assert!(integer("¹").is_err());
    assert!(integer("1__000").is_err());
    assert!(integer("0x__ff").is_err());
}

#[test]
fn core_tagged_float_uses_python_constructor_but_rejects_non_finite_json() {
    let tag = Tag {
        handle: YAML_TAG.into(),
        suffix: "float".into(),
    };
    let tagged = |s: &str| scalar(s.into(), TScalarStyle::SingleQuoted, Some(&tag));
    assert_eq!(tagged(" 1_250.5 ").unwrap(), json!(1250.5));
    assert_eq!(tagged("-0:12.5").unwrap(), json!(-12.5));
    assert_eq!(
        tagged("-0.0").unwrap().as_f64().unwrap().to_bits(),
        (-0.0_f64).to_bits()
    );
    assert!(tagged(".inf").is_err());
    assert!(tagged(".nan").is_err());
    assert_eq!(
        scalar("0:12.5".into(), TScalarStyle::Plain, None).unwrap(),
        json!("0:12.5")
    );
}

#[test]
fn yaml_pairs_are_arrays_not_maps() {
    let metadata =
        |yaml: &str| core_frontmatter(format!("---\nmetadata: {yaml}\n---\n").as_bytes());
    assert_eq!(
        metadata("!!pairs [{a: 1}, {a: 2}, {3: true}]").unwrap(),
        json!({"metadata":[["a",1],["a",2],[3,true]]})
    );
    assert_eq!(
        metadata("!!omap [{z: 0}, {a: 1}]").unwrap(),
        json!({"metadata":[["z",0],["a",1]]})
    );
    assert!(metadata("!!pairs [{a: 1, b: 2}]").is_err());
    assert!(metadata("!!omap [text]").is_err());
    assert!(metadata("{3: true}").is_err());
}

#[test]
fn recognizes_common_resource_types_without_decompressing_them() {
    for (path, mime_type) in [
        ("docs/manual.epub", "application/epub+zip"),
        ("docs/nested/archive.tar.gz", "application/x-tar"),
        ("docs/short.tgz", "application/x-tar"),
        ("assets/icon.SVGZ", "image/svg+xml"),
        ("assets/header.woff2", "font/woff2"),
        ("assets/fixture.WASM", "application/wasm"),
        ("assets/archive.gz", "application/octet-stream"),
        ("docs.v1/README", "application/octet-stream"),
        ("assets/.json", "application/octet-stream"),
        ("assets/.json.gz", "application/octet-stream"),
        ("assets/...js", "application/octet-stream"),
        ("assets/.hidden.js", "text/javascript"),
        ("assets/.MD", "text/markdown"),
        ("assets/app.WEBMANIFEST", "application/manifest+json"),
        ("references/captions.vtt.gz", "text/vtt"),
        ("references/captions.srt", "text/plain"),
        ("references/overview.rst", "text/prs.fallenstein.rst"),
        ("references/change.PATCH", "text/x-diff"),
        ("assets/photo.HEIC", "image/heic"),
        ("assets/photo.heif", "image/heif"),
        ("assets/audio.oga", "audio/ogg"),
        ("assets/video.ogv", "video/ogg"),
        ("assets/audio.aac", "audio/aac"),
        ("assets/app.apk", "application/vnd.android.package-archive"),
        ("assets/archive.7z", "application/x-7z-compressed"),
        ("assets/archive.tz", "application/x-tar"),
    ] {
        assert_eq!(mime(path), mime_type, "{path}");
    }
}

#[test]
fn python_core_values_and_manifest_bound_resources() {
    assert_eq!(
        core_frontmatter(CORE).unwrap(),
        json!({
            "name":"scalar-types", "description":"YAML scalar fixture.",
            "metadata":{"on":"yes","quoted":"off","date":"2026-01-01","pinned":"012"},
            "example":[true,false,null,12,10,18,100.0],
        })
    );
    let fixture = Fixture {
        files: Tree::from([
            (
                "SKILL.md".into(),
                File {
                    content: CORE.to_vec(),
                    executable: false,
                },
            ),
            (
                "refs/é %.md".into(),
                File {
                    content: b"guide\n".to_vec(),
                    executable: false,
                },
            ),
            (
                "assets/sample.bin".into(),
                File {
                    content: vec![0xff, 0],
                    executable: false,
                },
            ),
        ]),
        reviewed: true,
    };
    let root = "skill://versions/1.0.0/scalar-types/";
    let listed = project(&fixture, "skills/list", &Map::new()).unwrap();
    let direct = project(&fixture, "skills/get", &select(&format!("{root}SKILL.md"))).unwrap();
    assert_eq!(listed["skills"][0], direct["skill"]);
    let guide = format!("{root}refs/%C3%A9%20%25.md");
    assert_eq!(
        project(&fixture, "resources/read", &select(&guide)).unwrap()["contents"][0]["text"],
        "guide\n"
    );
    let binary = format!("{root}assets/sample.bin");
    assert_eq!(
        project(&fixture, "resources/read", &select(&binary)).unwrap()["contents"][0]["blob"],
        "/wA="
    );
    let fixture = Fixture {
        reviewed: false,
        ..fixture
    };
    assert!(matches!(
        project(&fixture, "resources/read", &select(&guide)),
        Err(CallError::NotFound)
    ));
}

#[test]
fn raw_resources_keep_review_and_manifest_checks_with_large_integers() {
    fn fixture(frontmatter: &str, reviewed: bool) -> Fixture {
        Fixture {
            files: Tree::from([
                (
                    "SKILL.md".into(),
                    File {
                        content: format!("---\n{frontmatter}\n---\nInstruction.\n").into_bytes(),
                        executable: false,
                    },
                ),
                (
                    "references/guide.md".into(),
                    File {
                        content: b"Guide.\n".to_vec(),
                        executable: false,
                    },
                ),
            ]),
            reviewed,
        }
    }

    let root = "skill://versions/1.0.0/scalar-types/";
    let skill = select(&format!("{root}SKILL.md"));
    let guide = select(&format!("{root}references/guide.md"));
    let missing = select(&format!("{root}references/missing.md"));
    let large = "name: scalar-types\ndescription: Fixture\nmetadata: [18446744073709551616, -9223372036854775809, 0x10000000000000000]";
    let reviewed = fixture(large, true);
    for (method, params) in [("skills/list", &Map::new()), ("skills/get", &skill)] {
        let mut exact = ExactFrontmatter::new();
        super::project(&reviewed, method, params, &mut exact).unwrap();
        let raw = exact.remove(&format!("{root}SKILL.md")).unwrap();
        assert!(exact.is_empty());
        assert!(std::str::from_utf8(&raw)
            .unwrap()
            .contains("[18446744073709551616,-9223372036854775809,18446744073709551616]"));
    }
    let resources = project(&reviewed, "resources/list", &Map::new()).unwrap();
    assert_eq!(resources["resources"].as_array().unwrap().len(), 2);
    assert_eq!(resources["resources"][0]["description"], "Fixture");
    assert_eq!(
        project(&reviewed, "resources/read", &skill).unwrap()["contents"][0]["text"],
        std::str::from_utf8(&reviewed.files["SKILL.md"].content).unwrap()
    );
    assert_eq!(
        project(&reviewed, "resources/read", &guide).unwrap()["contents"][0]["text"],
        "Guide.\n"
    );
    assert!(matches!(
        project(&reviewed, "resources/read", &missing),
        Err(CallError::NotFound)
    ));

    let too_large = format!("{large}\nwide: {}", "9".repeat(4301));
    let aliased_over_limit = format!(
        "{large}\nwide: &wide {}\nrepeat: [{}]",
        "9".repeat(4300),
        vec!["*wide"; 64].join(",")
    );
    for denied in [
        fixture(large, false),
        fixture(
            &format!("{large}\nunsupported: {{18446744073709551616: key}}"),
            true,
        ),
        fixture(&format!("{large}\nunsupported: .nan"), true),
        fixture(
            "name: scalar-types\ndescription: 18446744073709551616",
            true,
        ),
        fixture(&too_large, true),
        fixture(&aliased_over_limit, true),
    ] {
        assert_eq!(
            project(&denied, "resources/list", &Map::new()).unwrap()["resources"],
            json!([])
        );
        assert!(matches!(
            project(&denied, "resources/read", &guide),
            Err(CallError::NotFound)
        ));
    }
}
