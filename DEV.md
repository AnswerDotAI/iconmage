# Development notes

## The bundled Icon Composer document

Apple documents `.icon` as the Icon Composer artifact but does not publish its JSON schema. `iconmage/templates/silhouette.icon` began as a document saved by Icon Composer 1.6 and verified with Xcode 26.6. The package contains only `icon.json` and our placeholder SVG. `create_icon()` copies the document, replaces `Assets/artwork.svg`, and changes the known background field.

Do not generate a new schema from assumptions. When a future Xcode rejects the template, open the shipped document in that Xcode's Icon Composer, save it, inspect the small diff, and replace the template after the real integration test passes.

`ictool_path()` derives Icon Composer's executable from `xcode-select -p`. The path is inside Xcode's `Contents/Applications`, not the unrelated `xcrun ictool`. `render_icon()` supplies width, height, and scale because Icon Composer 1.6 requires all three.

## Compilation order

`compile_icon()` runs `xcrun actool` and returns the partial plist rather than editing an app. Builders can merge those entries with their own metadata and sign once after all resources are final.

`install_icon()` is the opinionated convenience path. It compiles into `Contents/Resources`, merges `Info.plist`, and signs only when `identity` is supplied. Calling it without an identity on an already signed app invalidates that signature, as any resource edit would.

`verify_app()` reads the catalog with `assetutil`, requires at least one `Icon Image` matching `CFBundleIconName`, checks the fallback ICNS and plist keys, then asks `codesign` to verify both the seal and designated requirement.

## Agent workflow

`generate_icon()` uses three forced fastllm tool calls rather than parsing prose or fenced JSON:

1. Generate a structured brief and several inline SVG candidates. Reject malformed SVG and local file paths. At least two valid candidates must remain.
2. Select a candidate after seeing Default, Dark, Tinted Light, and 32-pixel renders.
3. Revise the selected SVG from the critique, then compare the source and revision in the next round.

`fastllm.acomplete` returns a final `Completion`, handling required streaming for the Codex Responses endpoint. The judge and reviser share each candidate's previews. Later rounds render only the new revision. The default `codex/gpt-5.6-terra` model uses the existing Codex authentication file. Other fastllm model strings work when their provider credentials are configured.

The final `.icon` contains the selected SVG. A sibling generation manifest keeps the original prompt, structured brief, model, selected candidate, and every critique. Live model calls stay out of pytest because they spend tokens and depend on credentials.

## Testing

`tests/test_iconmage.py` guards the undocumented Apple boundary with real tools. It creates a document from SVG, renders all six appearances, compiles a temporary app, merges its plist, signs it ad hoc, and verifies the resulting catalog and signature. Mocks would only restate our command arguments and would miss the format breakage this test exists to detect.

Imp is the first production consumer. `macmage.swifttool.mk_app()` calls `compile_icon()` before its existing Developer ID signing and archive steps.
