#!/usr/bin/env python3
"""Generate the Xcode project for ABUELA (Godot 4.7.2) from the official iOS export template.

This does what Godot's iOS exporter does, without the editor:
  * copy the template (ios.zip from the official export templates)
  * rename godot_apple_embedded -> <NAME>, libgodot.ios.release.xcframework -> <NAME>.xcframework
  * put the game pack next to the project as <NAME>.pck
  * fill every $placeholder of project.pbxproj / Info.plist / entitlements / scheme
  * generate the AppIcon asset from the game's own icon

Usage:  build_ios.py [game.pck] [output_dir]
Then (macOS only), see the 'ios' job of .github/workflows/main.yml:
  xcodebuild ... CODE_SIGNING_ALLOWED=NO build   ->  unsigned .ipa (sign it with Sideloadly/AltStore)
"""
import io, os, re, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME = 'ABUELA'
DISPLAY = 'ABUELA v3.0.9 Port'
BUNDLE_ID = os.environ.get('ABUELA_IOS_BUNDLE_ID', 'com.abuela.port')
SHORT_VERSION = '3.0.9'
VERSION = '1'
DEPLOY_TARGET = '14.0'
TEMPLATE = os.environ.get('GODOT_IOS_TEMPLATE', os.path.join(ROOT, 'templates', 'ios.zip'))
ICON_PNG = os.path.join(ROOT, 'assets', 'icon.png')


def ensure_template():
    if os.path.exists(TEMPLATE):
        return
    ver = os.environ.get('GODOT_VERSION', '4.7.2')
    url = ('https://github.com/godotengine/godot/releases/download/%s-stable/'
           'Godot_v%s-stable_export_templates.tpz' % (ver, ver))
    os.makedirs(os.path.dirname(TEMPLATE), exist_ok=True)
    subprocess.run([sys.executable, os.path.join(HERE, 'fetch_template.py'), url,
                    'templates/ios.zip', TEMPLATE], check=True)


def xid(n):
    """Deterministic 24-hex object id for the entries we add to the pbxproj."""
    return 'AB%022X' % n


def main():
    pck = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'out', 'game_touch.pck')
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'out', 'ios_project')
    ensure_template()
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    with zipfile.ZipFile(TEMPLATE) as z:
        z.extractall(out)

    # ---- rename template pieces to the project name
    os.rename(os.path.join(out, 'godot_apple_embedded.xcodeproj'), os.path.join(out, NAME + '.xcodeproj'))
    app = os.path.join(out, NAME)
    os.rename(os.path.join(out, 'godot_apple_embedded'), app)
    os.rename(os.path.join(app, 'godot_apple_embedded-Info.plist'), os.path.join(app, NAME + '-Info.plist'))
    os.rename(os.path.join(app, 'godot_apple_embedded.entitlements'), os.path.join(app, NAME + '.entitlements'))
    schemes = os.path.join(out, NAME + '.xcodeproj', 'xcshareddata', 'xcschemes')
    os.rename(os.path.join(schemes, 'godot_apple_embedded.xcscheme'), os.path.join(schemes, NAME + '.xcscheme'))
    shutil.copytree(os.path.join(out, 'libgodot.ios.release.xcframework'), os.path.join(out, NAME + '.xcframework'))
    shutil.copyfile(pck, os.path.join(out, NAME + '.pck'))
    os.remove(os.path.join(out, 'data.pck'))      # empty placeholder in the template

    # ---- app icon (single 1024 px, no alpha)
    from PIL import Image
    icon = Image.open(ICON_PNG).convert('RGB').resize((1024, 1024), Image.LANCZOS)
    iconset = os.path.join(app, 'Images.xcassets', 'AppIcon.appiconset')
    os.makedirs(iconset, exist_ok=True)
    icon.save(os.path.join(iconset, 'icon-1024.png'))
    with open(os.path.join(iconset, 'Contents.json'), 'w') as f:
        f.write('{"images":[{"filename":"icon-1024.png","idiom":"universal","platform":"ios","size":"1024x1024"}],'
                '"info":{"author":"xcode","version":1}}')

    # ---- MoltenVK (linked + embedded, same entries the exporter writes)
    mvk_file, mvk_fref, mvk_embed = xid(1), xid(2), xid(3)
    repl = {
        '$moltenvk_buildfile':
            '%s /* MoltenVK.xcframework in Frameworks */ = {isa = PBXBuildFile; fileRef = %s /* MoltenVK.xcframework */; };\n'
            '\t\t%s /* MoltenVK.xcframework in Embed Frameworks */ = {isa = PBXBuildFile; fileRef = %s /* MoltenVK.xcframework */; '
            'settings = {ATTRIBUTES = (CodeSignOnCopy, ); }; };' % (mvk_file, mvk_fref, mvk_embed, mvk_fref),
        '$moltenvk_fileref':
            '%s /* MoltenVK.xcframework */ = {isa = PBXFileReference; lastKnownFileType = wrapper.xcframework; '
            'name = MoltenVK.xcframework; path = MoltenVK.xcframework; sourceTree = "<group>"; };' % mvk_fref,
        '$moltenvk_buildphase': '%s /* MoltenVK.xcframework in Frameworks */,' % mvk_file,
        '$moltenvk_buildgrp': '%s /* MoltenVK.xcframework */,' % mvk_fref,
        '$pbx_embeded_frameworks': '%s /* MoltenVK.xcframework in Embed Frameworks */,' % mvk_embed,
        # no storyboard: UILaunchScreen in the plist gives a full-screen (non letterboxed) launch
        '$pbx_launch_screen_build_reference': '', '$pbx_launch_screen_file_reference': '',
        '$pbx_launch_screen_copy_files': '', '$pbx_launch_screen_build_phase': '',
        '$pbx_locale_build_reference': '', '$pbx_locale_file_reference': '',
        '$modules_buildfile': '', '$modules_fileref': '', '$modules_buildphase': '', '$modules_buildgrp': '',
        '$additional_pbx_files': '', '$additional_pbx_frameworks_build': '',
        '$additional_pbx_frameworks_refs': '', '$additional_pbx_resources_build': '',
        '$additional_pbx_resources_refs': '',
        '$bundle_identifier': BUNDLE_ID,
        '$short_version': SHORT_VERSION,
        '$version': VERSION,
        '$godot_archs': 'arm64', '$valid_archs': 'arm64',
        '$targeted_device_family': '1,2',
        '$os_deployment_target': 'IPHONEOS_DEPLOYMENT_TARGET = %s;' % DEPLOY_TARGET,
        '$sdkroot': 'iphoneos',
        '$linker_flags': '-ObjC',
        '$team_id': '""',
        '$code_sign_identity_debug': '', '$code_sign_identity_release': '',
        '$code_sign_style_debug': 'Manual', '$code_sign_style_release': 'Manual',
        '$provisioning_profile_uuid_debug': '', '$provisioning_profile_uuid_release': '',
        '$provisioning_profile_specifier_debug': '', '$provisioning_profile_specifier_release': '',
        '$binary': NAME,
        '$name': DISPLAY,
    }
    plist_repl = {
        '$signature': '????',
        '$docs_in_place': '<false/>', '$docs_sharing': '<false/>',
        '$required_device_capabilities': '<string>arm64</string>',
        '$camera_usage_description': 'Not used', '$photolibrary_usage_description': 'Not used',
        '$microphone_usage_description': 'Not used',
        '$interface_orientations':
            '<string>UIInterfaceOrientationLandscapeLeft</string><string>UIInterfaceOrientationLandscapeRight</string>',
        '$ipad_interface_orientations':
            '<string>UIInterfaceOrientationLandscapeLeft</string><string>UIInterfaceOrientationLandscapeRight</string>',
        '$additional_plist_content': '',
        '$plist_launch_screen_name': '<key>UILaunchScreen</key><dict/>',
        '$entitlements_full': '',
        '$binary': NAME,
    }

    def fill(path, table):
        with open(path, encoding='utf-8') as f:
            txt = f.read()
        # longest placeholder first so that e.g. $moltenvk_buildfile never loses to a shorter prefix
        for k in sorted(table, key=len, reverse=True):
            txt = txt.replace(k, table[k])
        left = re.findall(r'\$[a-z_]+', txt)
        if left:
            print('  ! unresolved in %s: %s' % (os.path.basename(path), sorted(set(left))))
        with open(path, 'w', encoding='utf-8') as f:
            f.write(txt)

    fill(os.path.join(out, NAME + '.xcodeproj', 'project.pbxproj'), repl)
    fill(os.path.join(app, NAME + '-Info.plist'), plist_repl)
    fill(os.path.join(app, NAME + '.entitlements'), plist_repl)
    fill(os.path.join(app, 'dummy.cpp'), {'$cpp_code': (
        '// the exporter generates these from the plugin list; this port has no plugins\n'
        'void godot_apple_embedded_plugins_initialize() {}\n'
        'void godot_apple_embedded_plugins_deinitialize() {}\n')})
    fill(os.path.join(schemes, NAME + '.xcscheme'), {'$binary': NAME, '$default_build_config': 'Release'})
    # the template's own display-name key must reach the plist; it is a build setting, nothing to do
    print('iOS project ready: %s (scheme %s)' % (out, NAME))


if __name__ == '__main__':
    main()
