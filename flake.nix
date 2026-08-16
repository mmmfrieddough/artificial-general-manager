{
  description = "Artificial General Manager development toolchain";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs =
    { nixpkgs, ... }:
    let
      forEachSystem =
        f:
        nixpkgs.lib.genAttrs [
          "aarch64-darwin"
          "aarch64-linux"
          "x86_64-linux"
        ] (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forEachSystem (pkgs: {
        default = pkgs.mkShell {
          packages = [
            pkgs.python314
            pkgs.uv
            pkgs.just
            pkgs.nodejs
            # `nix fmt` finds the repository root by running `git`, and the
            # macOS system stub is not usable from inside this shell.
            pkgs.git
          ];

          # The shell owns the interpreter: uv resolves the workspace against
          # this one instead of downloading a second copy that only it can see.
          env = {
            UV_PYTHON = pkgs.python314.interpreter;
            UV_PYTHON_DOWNLOADS = "never";
          };
        };
      });

      formatter = forEachSystem (pkgs: pkgs.nixfmt-tree);
    };
}
