{
  config,
  modulesPath,
  pkgs,
  nix-openclaw,
  ...
}:

let
  gateway = config.services.openclaw-gateway;

  secretsFile = "/etc/openclaw/secrets.env";
  artifacts = "/var/lib/agm/assembled-context";
  workspace = "/var/lib/agm/workspace";
  shipped = ../../openclaw/workspace;

  assembleWorkspace = pkgs.writeShellApplication {
    name = "agm-assemble-workspace";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.e2fsprogs # chattr and lsattr
      pkgs.findutils
      pkgs.gnugrep
    ];
    text = builtins.readFile ./assemble-workspace.sh;
  };

  # The Codex CLI's credential file is what the subscription route reads, under
  # a home named here rather than left to the service user's: a home holding no
  # credential fails the turn, and nothing earlier than that turn says so.
  codexHome = "${gateway.stateDir}/codex";
  deliveredCredential = "/etc/openclaw/codex-auth.json";

  # Single-file and standard-library only, so an interpreter is the whole
  # environment it needs.
  assembledContext = pkgs.writeScriptBin "agm-assembled-context" (
    "#!${pkgs.python3}/bin/python3\n" + builtins.readFile ../assembled-context/emit.py
  );

  contextProbe = pkgs.writeShellApplication {
    name = "agm-context-probe";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.util-linux
    ];
    text = ''
      session="agent:main:deploy-$(date -u +%Y%m%dT%H%M%SZ)"

      # The runtime records what it assembled only while assembling it, so a
      # turn has to run. `--local` because the Gateway's websocket wants
      # credentials this installation does not hold, and a reply reaches nobody
      # without `--deliver`.
      runuser -u ${gateway.user} -- env \
        OPENCLAW_CONFIG_PATH=${gateway.configPath} \
        OPENCLAW_STATE_DIR=${gateway.stateDir} \
        CODEX_HOME=${codexHome} \
        ${gateway.package}/bin/openclaw agent --local --agent main \
        --session-key "$session" \
        --message 'Deploy context probe. Nothing is expected of you.' > /dev/null

      set -a
      # shellcheck disable=SC1091 # the file exists only on the host
      . ${secretsFile}
      set +a

      ${assembledContext}/bin/agm-assembled-context \
        --state-dir ${gateway.stateDir} \
        --agent main \
        --session-key "$session" \
        --workspace ${workspace} \
        --installed ${shipped} \
        --secret-env TELEGRAM_BOT_TOKEN \
        --output ${artifacts}/"''${session#agent:main:}".md
    '';
  };
in

{
  imports = [
    ./disk.nix
    # The provider runs QEMU with virtio devices, and the modules that reach a
    # virtio disk are not among the ones the initrd carries by default.
    "${modulesPath}/profiles/qemu-guest.nix"
  ];

  nixpkgs.hostPlatform = "x86_64-linux";

  networking.hostName = "agm";

  # No key is declared for root on purpose. That leaves
  # `/etc/ssh/authorized_keys.d/root`, which sshd reads already and no rebuild
  # rewrites, as the only place root's keys come from.
  services.openssh = {
    enable = true;
    settings.PasswordAuthentication = false;
    settings.KbdInteractiveAuthentication = false;
  };

  # Nothing builds here, so every closure on the disk was copied in by a deploy
  # and the superseded ones are pure cost. A month leaves room to roll a bad
  # deploy back.
  nix.gc = {
    automatic = true;
    options = "--delete-older-than 30d";
  };

  # Otherwise journald sizes itself at a tenth of the filesystem, four gigabytes
  # of a disk it also shares with `session.maintenance.maxDiskBytes`.
  services.journald.extraConfig = "SystemMaxUse=2G";

  environment.systemPackages = [ contextProbe ];

  systemd.tmpfiles.rules = [
    # Assembled prompt material, and the agent runs as another user.
    "d ${artifacts} 0700 root root - -"

    # The deploy's copy is root's, and this one is read by the node process
    # after it has dropped to its own user.
    "d ${codexHome} 0700 ${gateway.user} ${gateway.group} - -"

    # `C` copies only where nothing is, which is the decision rather than a
    # detail. The runtime refreshes this file in place, so rewriting it on every
    # converge would put a captured credential back over a newer one and stop
    # the agent authenticating days after a routine deploy. Rotation costs a stop
    # on the host in exchange, and `infra/README.md` carries what it takes.
    "C ${codexHome}/auth.json 0600 ${gateway.user} ${gateway.group} - ${deliveredCredential}"
  ];

  # `requiredBy` rather than only `before`: ordering alone would let the Gateway
  # start behind a failed assembly.
  systemd.services.agm-workspace = {
    description = "Assemble the agent's workspace";
    requiredBy = [ "${gateway.unitName}.service" ];
    before = [ "${gateway.unitName}.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = "${assembleWorkspace}/bin/agm-assemble-workspace ${shipped} ${../../openclaw/memory-seed} ${workspace} ${gateway.user} ${gateway.group}";
    };
  };

  services.openclaw-gateway = {
    enable = true;
    # The module's own default resolves against the host's package set, which
    # carries a different release under the same name. This is the one the rest
    # of the repository is pinned to and the one its observations describe.
    package = nix-openclaw.packages.${pkgs.stdenv.hostPlatform.system}.openclaw-gateway;
    configFile = ../../openclaw/config/openclaw.json;
    # Without a leading `-`, so a host missing its secrets fails the unit rather
    # than starting a Gateway with no bot token and no Telegram to poll.
    environmentFiles = [ secretsFile ];
    environment.CODEX_HOME = codexHome;
  };

  # The unit appends its output to a file instead of the journal, so nothing
  # else bounds it. Truncating in place keeps the descriptor the running
  # process is holding open.
  services.logrotate.settings.openclaw-gateway = {
    files = config.services.openclaw-gateway.logPath;
    maxsize = "128M";
    copytruncate = true;
    compress = true;
  };

  # Not the nixpkgs version, and not to be raised on a host the deploy
  # converges: it holds state at the shapes the first installation created.
  system.stateVersion = "26.05";
}
