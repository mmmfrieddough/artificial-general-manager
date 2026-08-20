{
  config,
  modulesPath,
  pkgs,
  nix-openclaw,
  ...
}:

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

  # Otherwise journald sizes itself at a tenth of the filesystem, which is four
  # gigabytes of a disk chosen with no margin to give away.
  services.journald.extraConfig = "SystemMaxUse=512M";

  services.openclaw-gateway = {
    enable = true;
    # The module's own default resolves against the host's package set, which
    # carries a different release under the same name. This is the one the rest
    # of the repository is pinned to and the one its observations describe.
    package = nix-openclaw.packages.${pkgs.stdenv.hostPlatform.system}.openclaw-gateway;
    configFile = ../../openclaw/config/openclaw.json;
    # Without a leading `-`, so a host missing its secrets fails the unit rather
    # than starting a Gateway with no bot token and no Telegram to poll.
    environmentFiles = [ "/etc/openclaw/secrets.env" ];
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
