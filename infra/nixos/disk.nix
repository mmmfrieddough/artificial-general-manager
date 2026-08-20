# The whole disk, wiped and repartitioned by the installer on first creation.
# One root filesystem and nothing else, because a boundary drawn anywhere in
# 40 GB is capacity that cannot move to whichever side fills first.
{
  disko.devices.disk.main = {
    device = "/dev/sda";
    content = {
      type = "gpt";
      partitions = {
        # GRUB embeds its core image here rather than in the gap after the
        # partition table, which a GPT disk does not have.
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
