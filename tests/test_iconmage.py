import plistlib, shutil, pytest

from iconmage import RENDITIONS, create_icon, install_icon, render_icon, verify_app

SVG = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
<circle cx="512" cy="512" r="300" fill="#241033"/>
</svg>'''


def test_generated_candidates(tmp_path):
    from iconmage.agent import _valid_candidates
    path = tmp_path/'local.svg'
    path.write_text(SVG)
    items = [dict(name='file', svg=str(path)), dict(name='broken', svg='<svg>'), dict(name='blank', svg=None), {},
             dict(name='circle', svg=SVG), dict(name='small', svg=SVG.replace('300','200'))]
    assert [o.name for o in _valid_candidates(items)] == ['circle','small']
    with pytest.raises(ValueError): _valid_candidates(items[:-1])


def test_icon_pipeline(tmp_path):
    svg = tmp_path/'artwork.svg'
    svg.write_text(SVG)
    icon = create_icon(svg, tmp_path/'AppIcon.icon', background='#fff2d5')
    with pytest.raises(ValueError): create_icon(SVG.replace('300','200'), icon, background='bad color', overwrite=True)
    assert (icon/'Assets/artwork.svg').read_text() == SVG
    with pytest.raises(ValueError): create_icon(SVG, icon/'Assets', overwrite=True)
    create_icon(svg, icon, overwrite=True)
    renders = render_icon(icon, tmp_path/'renders')
    assert set(renders) == set(RENDITIONS)
    assert all(o.stat().st_size > 1000 for o in renders.values())

    app = tmp_path/'IconTest.app'
    macos = app/'Contents/MacOS'
    macos.mkdir(parents=True)
    shutil.copyfile('/usr/bin/true', macos/'IconTest')
    (macos/'IconTest').chmod(0o755)
    info = dict(CFBundleIdentifier='com.answerdotai.icontest', CFBundleExecutable='IconTest',
        CFBundleName='IconTest', CFBundlePackageType='APPL')
    (app/'Contents/Info.plist').write_bytes(plistlib.dumps(info))

    install_icon(icon, app, deployment_target='14.0', identity='-')
    info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
    report = verify_app(app)
    assert info['CFBundleIconName'] == info['CFBundleIconFile'] == 'AppIcon'
    assert report['icon_images'] >= 1
    assert report['icon'] == 'AppIcon'
