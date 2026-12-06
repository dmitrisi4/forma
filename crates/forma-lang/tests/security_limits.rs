use forma_core::Scene;
use forma_lang::{eval_script, Dialect};

#[test]
fn rejects_oversized_identifiers_before_assignment_or_hint_search() {
    for code in [format!("{} = 1", "a".repeat(257)), "b".repeat(257)] {
        let mut scene = Scene::new();
        let err = eval_script(&mut scene, Dialect::Pipe, &code)
            .expect_err("oversized identifiers must not enter parser state or suggestions");
        assert!(err.contains("identifier exceeds"), "{err}");
        assert!(scene.scalars().is_empty());
    }
}

#[test]
fn accepts_normal_names_and_preserves_typo_suggestions() {
    let mut scene = Scene::new();
    eval_script(&mut scene, Dialect::Pipe, "flange = box(1,1,1)").unwrap();
    let err = eval_script(&mut scene, Dialect::Pipe, "flnge").unwrap_err();
    assert!(err.contains("did you mean 'flange'"), "{err}");
    let err = eval_script(&mut scene, Dialect::Pipe, "bx(1,1,1)").unwrap_err();
    assert!(err.contains("did you mean 'box'"), "{err}");
    let name = "x".repeat(256);
    eval_script(
        &mut scene,
        Dialect::Pipe,
        &format!("{name} = 7\nanswer = {name}"),
    )
    .unwrap();
    assert_eq!(scene.scalars().get("answer"), Some(&7.0));
}

#[test]
fn host_supplied_scalar_names_cannot_trigger_unbounded_suggestions() {
    let mut scene = Scene::new();
    scene.set_scalar("x".repeat(20_000), 1.0);
    let err = eval_script(&mut scene, Dialect::Pipe, "missing").unwrap_err();
    assert!(err.contains("unknown identifier"), "{err}");
    assert!(!err.contains("did you mean"), "{err}");
}

#[test]
fn part_typo_suggestions_survive_many_unrelated_scalars() {
    let mut scene = Scene::new();
    for i in 0..64 {
        scene.set_scalar(format!("unrelated_{i:03}"), f64::from(i));
    }
    eval_script(&mut scene, Dialect::Pipe, "flange = box(1,1,1)").unwrap();
    let err = eval_script(&mut scene, Dialect::Pipe, "flnge").unwrap_err();
    assert!(err.contains("did you mean 'flange'"), "{err}");
}

#[test]
fn long_valid_names_skip_expensive_typo_suggestions() {
    let mut scene = Scene::new();
    scene.set_scalar("x".repeat(128), 1.0);
    let query = format!("{}y", "x".repeat(127));
    let err = eval_script(&mut scene, Dialect::Pipe, &query).unwrap_err();
    assert!(err.contains("unknown identifier"), "{err}");
    assert!(
        !err.contains("did you mean"),
        "long names must skip hints: {err}"
    );
}
