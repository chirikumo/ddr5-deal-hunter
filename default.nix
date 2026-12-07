{ pkgs ? import (builtins.fetchTarball "https://channels.nixos.org/nixos-26.11/nixexprs.tar.xz") {} }:

let
  inherit (pkgs) lib;
  inherit (lib) fileset;
  version = "1.1.0";
  python = pkgs.python3.withPackages (ps: with ps; [
    beautifulsoup4
    defusedxml
    fastapi
    httpx
    protego
    python-dotenv
    sqlalchemy
    tzdata
    uvicorn
  ]);
  webSource = fileset.toSource {
    root = ./web;
    fileset = fileset.unions [
      ./web/index.html
      ./web/package.json
      ./web/package-lock.json
      ./web/src
      ./web/tsconfig.json
      ./web/vite.config.ts
    ];
  };
  frontend = if builtins.pathExists (./web + "/dist/index.html") then ./web + "/dist" else pkgs.buildNpmPackage {
    pname = "ddr5-deal-hunter-dashboard";
    inherit version;
    src = webSource;
    nodejs = pkgs.nodejs_24;
    npmDeps = pkgs.importNpmLock { npmRoot = webSource; };
    npmConfigHook = pkgs.importNpmLock.npmConfigHook;
    installPhase = ''
      runHook preInstall
      mkdir -p "$out"
      cp -r dist/. "$out/"
      runHook postInstall
    '';
  };
  menu = pkgs.makeDesktopItem {
    name = "ddr5-deal-hunter";
    desktopName = "DDR5 Deal Hunter";
    comment = "Track prices for desktop DDR5 2 × 16 GB kits";
    exec = "ddr5-deal-hunter";
    icon = "ddr5-deal-hunter";
    terminal = true;
    categories = [ "Utility" ];
  };
in
pkgs.stdenvNoCC.mkDerivation {
  pname = "ddr5-deal-hunter";
  inherit version;
  src = fileset.toSource {
    root = ./.;
    fileset = fileset.unions [
      (fileset.fileFilter (file: file.hasExt "py") ./hunter)
      ./sources.toml
      ./desktop/ddr5-deal-hunter.png
    ];
  };
  dontBuild = true;
  installPhase = ''
    runHook preInstall
    bundle="$out/share/ddr5-deal-hunter"
    mkdir -p "$out/bin" "$bundle/web/dist" "$out/share/applications" "$out/share/icons/hicolor/256x256/apps"
    cp -r hunter sources.toml "$bundle/"
    cp -r ${frontend}/. "$bundle/web/dist/"
    cp ${menu}/share/applications/ddr5-deal-hunter.desktop "$out/share/applications/"
    cp desktop/ddr5-deal-hunter.png "$out/share/icons/hicolor/256x256/apps/"

    cat > "$out/bin/ddr5-deal-hunter" <<'SH'
    #!${pkgs.runtimeShell}
    set -eu
    data_home="''${XDG_DATA_HOME:-$HOME/.local/share}"
    case "$data_home" in
      /*) ;;
      *) data_home="$HOME/.local/share" ;;
    esac
    user_dir="$data_home/DDR5-Deal-Hunter"
    export PYTHONPATH="@bundle@''${PYTHONPATH:+:$PYTHONPATH}"
    export PATH="${lib.makeBinPath [ pkgs.libnotify pkgs.xdg-utils ]}:$PATH"
    exec ${python}/bin/python -m hunter.local --data-dir "$user_dir/data" --config "$user_dir/.env" "$@"
    SH
    substituteInPlace "$out/bin/ddr5-deal-hunter" --replace-fail '@bundle@' "$bundle"
    chmod +x "$out/bin/ddr5-deal-hunter"
    runHook postInstall
  '';
  meta = {
    description = "Local price tracker for desktop DDR5 2 × 16 GB kits";
    homepage = "https://github.com/chirikumo/ddr5-deal-hunter";
    mainProgram = "ddr5-deal-hunter";
    platforms = lib.platforms.linux;
  };
}
