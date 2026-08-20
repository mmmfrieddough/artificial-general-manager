# The whole disk, wiped and repartitioned by the installer on first creation.
#
# One root filesystem and nothing else: the tier's 40 GB is the constraint the
# deployment is closest to, and every partition boundary drawn here is capacity
# that cannot move to whichever side fills first. The Nix store is the only
# thing on the host that grows without an operator, and it lives under root.
{
  disko.devices.disk.main = {
    type = "disk";
    device = "/dev/sda";
    content = {
      type = "gpt";
      partitions = {
        # GRUB embeds its core image here rather than in the gap after the
        # partition table, which a GPT disk does not have. It never holds a
        # filesystem and is never mounted.
        bios = {
          size = "1M";
          type = "EF02";
        };
        root = {
          size = "100%";
          content = {
            type = "filesystem";
            format = "ext4";
            mountpoint = "/";
          };
        };
      };
    };
  };
}
