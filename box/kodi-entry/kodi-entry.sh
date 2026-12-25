#!/bin/sh
# Kodi from the games menu, started by the phone remote: the launch that the main menu's Kodi entry uses (batocera-kodi), without its wait
L=emulatorlauncher; command -v $L >/dev/null || L=batocera-launch       # its name from Batocera 44 on
$L -system kodi -rom '' "$@"
rc=$?
case $rc in
    10) reboot ;;             # Kodi's own Reboot and Power off: the main menu entry passes these on, a game launch would not
    11) shutdown -h now ;;
    *) exit $rc ;;
esac
