#!/usr/bin/env python3
"""Two bugs of the Windows port (2026-12-30).

slow-phone-clock: the host wakes QEMU less often than every 1 ms, ticks that came before the guest's acknowledge were
lost and the 808 ran at 0.65 (window hidden: 0.06) of real time. The device's own tick and write functions run here.
wifi-search-forever: hostbridge.ldd loaded a second time did not find its installed device (source check only: the
behaviour needs a phone)."""
import os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GCC = next((g for g in (r'C:\msys64\ucrt64\bin\gcc.exe',) if os.path.exists(g)), None) or shutil.which('gcc') or shutil.which('cc')


def read(*p):
    with open(os.path.join(ROOT, *p), encoding='utf-8') as f:
        return f.read()


def function(src, head):
    i = src.index(head)
    return src[i:i + re.search(r'\n\t?}\n', src[i:]).end()]


STUBS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef int qemu_irq; typedef uint64_t hwaddr; typedef int ptimer_state;
typedef struct { qemu_irq irq; ptimer_state *timer; uint32_t freq, running, oneshot, limit, int_status, int_enable, owed; } SyborgTimerState;
static int level;
static void qemu_set_irq(qemu_irq i, int l) { level = l; }
#define ptimer_transaction_begin(t)
#define ptimer_transaction_commit(t)
#define ptimer_run(t, o)
#define ptimer_stop(t)
#define ptimer_set_limit(t, v, r)
#define ptimer_set_count(t, v)
'''
MAIN = r'''
static int serve(SyborgTimerState *s) { int n = 0; while (level) { n++; assert(n < 10000); syborg_timer_write(s, 6 << 2, 1, 4); } return n; }
int main(void)
{
    SyborgTimerState s = { 0 };
    syborg_timer_write(&s, 3 << 2, 100, 4); syborg_timer_write(&s, 5 << 2, 1, 4); syborg_timer_write(&s, 1 << 2, 1, 4);
    syborg_timer_tick(&s); assert(serve(&s) == 1);                          /* in time: one tick, one interrupt */
    for (int i = 0; i < 16; i++) syborg_timer_tick(&s);
    assert(serve(&s) == 16);                                               /* the bug: this was 1 */
    assert(serve(&s) == 0);
    for (int i = 0; i < 5000; i++) syborg_timer_tick(&s);
    assert(serve(&s) == OWED_MAX + 1);                                     /* a long stall is not replayed in full */
    for (int i = 0; i < 9; i++) syborg_timer_tick(&s);
    syborg_timer_write(&s, 1 << 2, 0, 4); assert(serve(&s) == 1);          /* stopped: nothing owed */
    syborg_timer_write(&s, 2 << 2, 1, 4); syborg_timer_write(&s, 1 << 2, 1, 4);
    syborg_timer_tick(&s); syborg_timer_tick(&s); assert(serve(&s) == 1);  /* one-shot never owes */
    return 0;
}
'''


class Timer(unittest.TestCase):
    @unittest.skipUnless(GCC, 'no host gcc')
    def test_late_ticks_are_delivered(self):
        src = read('src', 'qemu-syborg', 'hw', 'arm', 'syborg_timer.c')
        c = STUBS + re.search(r'#define OWED_MAX \d+', src).group(0) + '\n' + ''.join(function(src, 'static void syborg_timer_' + n + '(') for n in ('update', 'tick', 'write')) + MAIN
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.c'); exe = os.path.join(d, 't.exe')
            with open(p, 'w') as f:
                f.write(c)
            env = dict(os.environ, PATH=os.path.dirname(GCC) + os.pathsep + os.environ['PATH'])
            subprocess.run([GCC, '-o', exe, p], check=True, env=env)
            r = subprocess.run([exe], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)


class HostbridgeReload(unittest.TestCase):
    def test_installed_device_is_looked_up_first(self):
        src = read('src', 'standins', 'hostbridge', 'hostbridge.cpp')
        for head in ('TInt DHostBridge::Install()\n', 'DHostBridge* Bridge()\n'):
            body = function(src, head).split('{', 1)[1]
            self.assertTrue(body.lstrip().startswith('FindInstalled();'), head)


class WlanHardware(unittest.TestCase):
    def test_wlan_standin_needs_the_product_profile(self):
        """n8-wifi-off (2026-12-30): the WLAN driver without `[modem] product_profile` 0x108 = 1: WlanServer left -5"""
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import device
        for i in ('nokia-808-rm807', 'nokia-n8-rm596-v111-euro2'):
            p = device.load(i)
            self.assertIn('wlanldd', [s['name'] for s in p['standins']], i)
            self.assertEqual(device.get(p, 'modem.product_profile')['0x108'], 1, i)


if __name__ == '__main__':
    unittest.main()