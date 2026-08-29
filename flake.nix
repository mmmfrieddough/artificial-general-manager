{
  description = "Artificial General Manager deployed host";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

    # This release clears the `NFR-SEC-019` floor. It comes from nix-openclaw
    # rather than from nixpkgs so that the package here and the NixOS module
    # the host will use are one pin rather than two that have to agree
    # (`docs/archive/openclaw-release-pin.md`).
    #
    # No `inputs.nixpkgs.follows`: nix-openclaw's package set is the one its
    # release tag was built and tested against, and pointing it at ours would
    # move the build off that pin.
    nix-openclaw.url = "github:openclaw/nix-openclaw/v2026.7.1";

    # The declared disk layout the installer partitions against. Following our
    # nixpkgs keeps a second one out of the lock: the module takes its packages
    # from whichever configuration imports it either way.
    disko.url = "github:nix-community/disko";
    disko.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    {
      nixpkgs,
      nix-openclaw,
      disko,
      ...
    }:
    let
      forEachSystem =
        f:
        # The systems nix-openclaw builds for.
        nixpkgs.lib.genAttrs [
          "aarch64-darwin"
          "x86_64-linux"
        ] (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forEachSystem (pkgs: {
        # OpenClaw work gets its own shell: the gateway is a 700 MiB source
        # build no cache here can substitute, and nothing else needs it. The
        # gateway alone, not the `openclaw` bundle, whose extra tool set is
        # what the deployment keeps off the service.
        openclaw = pkgs.mkShell {
          packages = [
            nix-openclaw.packages.${pkgs.stdenv.hostPlatform.system}.openclaw-gateway
          ];
        };

        # Provisioning gets its own shell too: `ansible-core` arrives on a
        # second Python interpreter and adds roughly 700 MB of closure past it,
        # which every check run would otherwise carry for a deploy-only tool.
        infra = pkgs.mkShell {
          packages = [
            (pkgs.python3.withPackages (ps: [
              ps.ansible-core
              # What the pinned Hetzner collection imports.
              ps.requests
              ps.python-dateutil
            ]))
          ];
        };

        # The installers are their own shell for the reason the one above is:
        # roughly 400 MB that teardown, which also enters `infra`, never runs.
        host = pkgs.mkShell {
          packages = [
            pkgs.nixos-anywhere
            pkgs.nixos-rebuild
          ];
        };
      });

      # The deployed host. Its name here is the repository's, not the server's:
      # the deployment names the server after its own installation.
      nixosConfigurations.agm = nixpkgs.lib.nixosSystem {
        specialArgs = { inherit nix-openclaw; };
        modules = [
          disko.nixosModules.disko
          nix-openclaw.nixosModules.openclaw-gateway
          ./infra/nixos/configuration.nix
        ];
      };

      formatter = forEachSystem (pkgs: pkgs.nixfmt-tree);
    };
}
