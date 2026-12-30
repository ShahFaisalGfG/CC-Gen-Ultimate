# channel.py - how a later launch reaches this user's open window, with a Windows and a Linux side
#
#   address(prefix)            where this user's window listens (a name for QLocalServer)
#   own_account()              this user, as peer_account() names one
#   peer_account(handle)       who is at the other end of a socket QLocalSocket gave
#   peer_waits(handle)         True while the other end, whose data has all been read, is still connected
#   alone(name, ms)            a with-block only one process of this user is in; yields False when it isn't alone
#   clear_address(address)     take away what a window that ended by force left behind
#   may_come_forward()         let the other window come to the front

from __future__ import annotations

import sys

if sys.platform == "win32":
    from ccgen.system.channel_windows import (address, alone, clear_address, may_come_forward, own_account,
                                              peer_account, peer_waits)
else:
    from ccgen.system.channel_linux import (address, alone, clear_address, may_come_forward, own_account,
                                            peer_account, peer_waits)

__all__ = ["address", "alone", "clear_address", "may_come_forward", "own_account", "peer_account", "peer_waits"]
