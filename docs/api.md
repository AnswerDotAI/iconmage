---
title: API Reference
description: Create, render, compile, install, verify, and generate Apple Icon Composer bundles
module: iconmage
---

`iconmage` turns flat 1024-square SVG artwork into Apple Icon Composer (`.icon`) bundles, renders Apple's appearance previews via `ictool`, compiles `Assets.car` and `AppIcon.icns` via `actool`, and verifies the finished `.app` bundle.

## Icon pipeline

Build and preview an `.icon` document from an existing SVG, then compile it into app resources before signing or install it directly into an existing bundle.

```python
icon = create_icon('artwork.svg', 'AppIcon.icon', background='#fff2d5')
renders = render_icon(icon, 'previews')
plist_entries = compile_icon(icon, 'MyApp.app/Contents/Resources', '14.0')
```

{{< doc create_icon >}}

{{< doc render_icon >}}

{{< doc compile_icon >}}

{{< doc install_icon >}}

{{< doc verify_app >}}

## Agent icon generation

`generate_icon()` drafts multiple SVG candidates from a text brief, renders previews for visual critique, revises the strongest candidate, and returns an `IconResult` pointing to the `.icon` bundle, renders, and manifest.

```python
result = await generate_icon('A bold geometric weather icon', 'AppIcon.icon')
```

{{< doc generate_icon >}}

{{< doc IconResult >}}

{{< doc Candidate >}}

## Helpers

{{< doc validate_svg >}}

{{< doc sign_app >}}

{{< doc ictool_path >}}
