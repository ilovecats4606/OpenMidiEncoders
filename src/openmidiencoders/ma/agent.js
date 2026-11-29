// OpenMidiEncoders native agent (Frida), loaded into grandMA3 onPC (app_gma3.exe on Windows, app_gma3 on macOS).
//
// It gives grandMA3 the same hardware input a console produces, by posting MA's own input objects into
// the Pult's hardware queue (the queue the console drivers feed):
//   * DB::HWKeyEntry     console keys (Enums.VirtualKeyCode): Store, Please, 1, MA, X1, encoder keys, ...
//   * DB::HWEncoderEntry turns (Enums.EncoderType): dual encoders 5..14, level wheel 0, executor knobs 16
//                        (executor number or special executor, e.g. the Grand knob)
// and reads LED colours the way MA computes them for a console, and the key state its key LEDs show:
//   * the 10 dual encoder LEDs (BigCmdline's array, filled by the Pult tick)
//   * executor / special executor LEDs: MA's own Exec->playback object and object->LED colour virtual
//     functions, run on MA's UI thread
// and shows grandMA3's touch frame around executors whose fader is touched.
// Executor keys and X keys go through MA's own hardware key step, as a console's executor button does: MA decides
// itself whether the key runs its executor (Go+, Flash, ...) or completes the command line (Copy, Move, Store, ...).
// No code is modified or hooked, MA's or the system's (no Interceptor): a hook is code Frida has to patch in
// and out again, and taking hooks out while MA's threads run through them is where Frida itself can fail
// and take grandMA3 down. Everything that depends on the MA build is in PROFILES; other builds are refused.
//
// Two builds are known: Windows x64 (MSVC ABI) and macOS arm64 (Itanium C++ ABI, clang). The source is the same
// program, so the objects and steps are the same, but the profiles differ in:
//   * vtables: MSVC has one destructor slot and an RTTI locator at vt[-1]; Itanium has two destructor slots
//     (Execute is slot 2, not 1) and offset-to-top / typeinfo at vt[-2] / vt[-1] (the agent's context words in
//     front of a copied vtable start one word lower: SHIFT)
//   * MA's virtual function offsets of the other classes (Itanium vtables are longer) and some data offsets
//     (std::mutex is 64 bytes on macOS, so objects holding one are larger)
//   * HWEncoderEntry's own fields (Itanium packs them into the base class's tail padding)
//   * how an entry is allocated (macOS: MA's pool allocator with the pool as argument) and posted (macOS: one
//     call that runs the entry's prepare step, queues it and wakes the Pult thread)
//   * the hardware key step: on macOS it builds the key entry itself from a button template, then posts it
//   * executable memory: macOS needs MAP_JIT for code and keeps data in a separate read/write mapping
'use strict';
const DARWIN = Process.platform === 'darwin';
const mod = Process.getModuleByName(DARWIN ? 'app_gma3' : 'app_gma3.exe');
const base = mod.base;
// addresses in the profiles are relative to the module's preferred base (Mach-O: 0x100000000)
const rel = (rva) => base.add(rva);

const PROFILES = {
  '2.5.1.1': {
    os: 'windows',
    sig: [[0x1f8540, '48894c2408534883ec20'], [0x1f8210, '48894c2408534883ec20'], [0x127440, '48895c240848896c2410'],
          [0x3090e0, '40534883ec30488bc2c7'], [0x308db0, '40534883ec30488bc2c7'], [0xa1ce10, '4c8b819801000049b901'],
          [0x18b3280, '4883ec28488b0133d2ff'], [0x26aec0, '48895c24084889742410']],
    execSlot: 1, shift: 0,                             // vtable slot of Execute; context words below vt[-1]
    allocEnc: 0x1f8540, allocKey: 0x1f8210, vtEnc: 0x1c211d8, vtKey: 0x1cfe670, execEnc: 0x3090e0, execKey: 0x308db0,
    push: 0x127440, queue: 0x3c0, sem: 0x428,          // locked list + semaphore; entry->vf[3] before the push
    prepSlot: 3,
    sizeKey: 0xa0, sizeEnc: 0xa0,
    // HWEncoderEntry fields: encoder type (byte), detents, detents per turn, pressed (bytes)
    enc: { type: 0x90, clicks: 0x94, res: 0x98, pressed: 0x9c, pressedBytes: 4 },
    pultGlobal: 0x2f20da8, pultVt: 0x21ca9d0,          // live Gma3UI::Gma3Pult
    root: 0x2ee5920, keys: 0x1f8, keyTable: 0xa30, keyCode: 0xd0,
    registry: 0x75d0, list: 0x150, flags: 0x198, dispEnc: 0xe80, dispKey: 0xf78,
    vis: 0xe40, rebuild: 0x4f97b0, ctlVt: 0x227e968, ctlList: 0xed8,   // GridBase::Rebuild, Gma3UI::PresetEncoderControl
    refresh: 0x1310, cmdline: 0x190, led: 0x1f8,                       // bar refresh slot, BigCmdline's encoder LED colours
    keyCtx: 0x3f8, pressedSet: 0xd0, activeSet: 0x100,                 // BigCmdline's key handler: held keys, active functions
    children: 0xc8, count: 0xa0,                                       // Object: child array / count
    playObj: 0xae0, ledColor: 0xee0, defaultLed: 0x26aec0, playFn: 0x18b3280,   // Exec: playback object; object: LED colour
    vtExec: 0x1d2d368, vtSpecialExec: 0x1be56a0,                       // DB::Exec, DB::SpecialExecutor
    // touch frame: DB::ExecutorKeyStatus (global), its inline bit set of touched faders (white frame);
    // checked where the executor display reads them
    keyStatus: 0x2f17e60, vtKeyStatus: 0x1bde400, touchSet: 0x108, touchBits: 433,
    touchSig: [[0xd98b53, '4c8b0506f31702'], [0xd98b9d, '490fa38808010000']],
    // executor buttons: MA's hardware key step (Root, HWKeyEntry, Pult, BigCmdline), the part of a console key
    // press that runs before the entry is queued; hwHold: MA's "hold hardware keys back" flag (normally 0);
    // button: the entry's physical button record
    hwStep: 0x187d930, hwHold: 0x28d66ff, button: 0x28, hwMode: 'entry',
    hwSig: [[0x187d930, '488bc4574881ec90000000837a4002'], [0x187d963, 'e8e8b4a8fe84c0'], [0x187da3e, 'c6878400000001'],
            [0x187db45, '498d8fc0030000e8ef98'], [0x182a186, '488b0d93b76b01488d542420e869330500']],
    names: { root: '.?AVRoot@DB@@', big: '.?AVBigCmdline@DB@@', keyStatus: '.?AVExecutorKeyStatus@DB@@' },
  },
  // grandMA3 onPC 2.5.1.1 for macOS, arm64 slice of app_gma3 (addresses relative to 0x100000000)
  '2.5.1.1-mac-arm64': {
    os: 'darwin', version: '2.5.1.1',
    sig: [[0x17b5808, 'f44fbea9fd7b01a9fd430091f30300aa0864403968000037'],    // pool Alloc(pool)
          [0x1808428, 'ff0301d1f44f02a9fd7b03a9fdc30091f30300aaa8350090'],    // HW queue Post(queue, entry)
          [0x8374d8, '010300b4f44fbea9fd7b01a9fd430091f30300aaa8bf00d0'],     // HWKeyEntry::Execute
          [0x837828, '210800b4f657bda9f44f01a9fd7b02a9fd830091f30300aa'],     // HWEncoderEntry::Execute
          [0xd0f8d4, 'f657bda9f44f01a9fd7b02a9fd830091f30301aaf50300aa'],     // default LED colour
          [0x19ff024, 'fd7bbfa9fd030091080040f908ad47f90100805200013fd6']],   // Exec: playback object
    execSlot: 2, shift: 1,
    alloc: 0x17b5808, poolKey: 0x278f308, poolEnc: 0x278ede0,
    vtEnc: 0x20273e8, vtKey: 0x1f6d8e0, execEnc: 0x837828, execKey: 0x8374d8,
    post: 0x1808428, queue: 0x518,
    sizeKey: 0xa0, sizeEnc: 0x98,
    enc: { type: 0x89, clicks: 0x8c, res: 0x90, pressed: 0x94, pressedBytes: 2 },
    pultGlobal: 0x2b73a28, pultVt: 0x2461478,
    root: 0x64bd830, keys: 0x330, keyTable: 0xa30, keyCode: 0xd0,
    registry: 0x7738, list: 0x150, flags: 0x198, dispEnc: 0xed0, dispKey: 0x1020,
    vis: 0xe90, rebuild: 0, ctlVt: 0, ctlList: 0,      // no grid rebuild for encoder keys while the bar is hidden
    refresh: 0x1370, cmdline: 0x270, led: 0x1f8,      // refresh: Windows 0x1310 + 0x60 (matched on PresetBar and ScreenEncoderBar)
    keyCtx: 0x3f8, pressedSet: 0xd0, activeSet: 0x100,
    children: 0xc8, count: 0xa0,
    playObj: 0xb30, ledColor: 0xf30, defaultLed: 0xd0f8d4, playFn: 0x19ff024,
    vtExec: 0x2045138, vtSpecialExec: 0x1f8c748,
    keyStatus: 0x64f4f08, vtKeyStatus: 0x2251808, touchSet: 0x108, touchBits: 433,
    touchSig: [[0x167da44, 'a97302f02a8547f91f150671449940fa80130054f30301aa'],
               [0x167da5c, '492104914a0105910be85db90c1906917f0900718b01889a']],
    // the key step builds the entry from a button template: Step(Root, template, Pult, BigCmdline, station);
    // MA routes keys to Root+0x2e20 instead while that is set (a dialog that captures keys): then nothing is sent
    hwStep: 0x1a7bfe0, hwHoldRoot: 0x2e20, button: 0x28, hwMode: 'template',
    hwSig: [[0x1a7bfe0, 'ff8302d1f85f06a9f65707a9f44f08a9fd7b09a9fd430291'],
            [0x1a7c168, '32edb697800a0034602e40f9400000b5604a40f9681640f9'],
            [0x1a7c2bc, '80621491e10313aa5930f697684240b968000035681640f9'],
            [0x837630, 'f44fbea9fd7b01a9fd430091810a00b40c1840f94c0a00b4']],
    names: { root: 'N2DB4RootE', big: 'N2DB10BigCmdlineE', keyStatus: 'N2DB17ExecutorKeyStatusE' },
  },
};

const stats = { posted: 0, dropped: 0, lastError: '' };
let P = null, version = null, why = '';

function hex(p, n) { return Array.from(new Uint8Array(p.readByteArray(n))).map(b => b.toString(16).padStart(2, '0')).join(''); }
function sigsMatch(list) {
  for (const [rva, sig] of list) {
    if (rva + sig.length / 2 > mod.size) return 'module too small';
    if (hex(rel(rva), sig.length / 2) !== sig) return 'code mismatch at 0x' + rva.toString(16);
  }
  return '';
}
// the vtable slot of a virtual function, as an address
function vslot(vtRva, offset) { return rel(vtRva).add(offset).readPointer(); }
function matches(pr) {
  const r = sigsMatch(pr.sig);
  if (r) return r;
  if (!vslot(pr.vtEnc, 8 * pr.execSlot).equals(rel(pr.execEnc))) return 'encoder entry vtable mismatch';
  if (!vslot(pr.vtKey, 8 * pr.execSlot).equals(rel(pr.execKey))) return 'key entry vtable mismatch';
  if (!vslot(pr.vtExec, pr.playObj).equals(rel(pr.playFn))) return 'Exec vtable mismatch';
  return '';
}
for (const v in PROFILES) {
  if ((PROFILES[v].os === 'darwin') !== DARWIN) continue;
  let r; try { r = matches(PROFILES[v]); } catch (e) { r = String(e); }
  if (r === '') { P = PROFILES[v]; version = P.version || v; why = ''; break; }
  why += v + ': ' + r + '; ';
}
const compatible = P !== null;
const SHIFT = compatible ? P.shift : 0;
// RTTI name of the class whose vtable starts at vt: MSVC complete object locator, or Itanium typeinfo
function vtName(vt) {
  if (DARWIN) return vt.sub(8).readPointer().add(8).readPointer().readCString();
  const col = vt.sub(8).readPointer();
  return base.add(col.add(12).readU32()).add(16).readAnsiString();
}
function className(p) { return vtName(p.readPointer()); }   // of a C++ object
// the touch frame is checked on its own: without it everything else still works
function touchMatches(pr) {
  if (sigsMatch(pr.touchSig)) return false;
  return vtName(rel(pr.vtKeyStatus)) === pr.names.keyStatus;
}
let touchFits = false;
if (compatible) { try { touchFits = touchMatches(P); } catch (e) { touchFits = false; } }
// executor buttons are checked on their own too
function hwMatches(pr) {
  if (sigsMatch(pr.hwSig)) return false;
  return className(rel(pr.root).readPointer()) === pr.names.root;
}
let hwFits = false;
if (compatible) { try { hwFits = hwMatches(P); } catch (e) { hwFits = false; } }

let allocEnc, allocKey, post;
if (compatible) {
  if (DARWIN) {
    const alloc = new NativeFunction(rel(P.alloc), 'pointer', ['pointer']);
    allocEnc = () => alloc(rel(P.poolEnc));
    allocKey = () => alloc(rel(P.poolKey));
    const postFn = new NativeFunction(rel(P.post), 'void', ['pointer', 'pointer']);
    // MA's Post: the entry's prepare step, the locked queue, then the Pult thread is woken
    post = (pult, e) => postFn(pult.add(P.queue), e);
  } else {
    const ae = new NativeFunction(rel(P.allocEnc), 'pointer', ['pointer']);
    const ak = new NativeFunction(rel(P.allocKey), 'pointer', ['pointer']);
    allocEnc = () => ae(NULL);
    allocKey = () => ak(NULL);
    const queuePush = new NativeFunction(rel(P.push), 'void', ['pointer', 'pointer']);
    const releaseSemaphore = new NativeFunction(Process.getModuleByName('kernel32.dll').getExportByName('ReleaseSemaphore'),
      'int', ['pointer', 'int', 'pointer']);
    post = (pult, e) => {
      const prep = new NativeFunction(e.readPointer().add(8 * P.prepSlot).readPointer(), 'void', ['pointer']);   // entry->vf[3], as the driver does
      prep(e);
      queuePush(pult.add(P.queue), e);
      releaseSemaphore(pult.add(P.sem).readPointer(), 1, NULL);
    };
  }
}

// Code that runs on MA's UI thread as the Execute of an entry (vtable slot P.execSlot). The functions are
// position independent and copied into memory that is never freed: MA may still hold an entry after this
// agent is unloaded (a calculator keeps the key event that opened it).
// The context words are c[-k] = vt[-(k + SHIFT)]: below the RTTI locator (Windows) or below offset-to-top and
// typeinfo (macOS), which stay as they are in the copied vtable.
//
// cp_exec: hidden encoder bar. MA hands encoder events only to a bar whose whole parent chain is
// visible; this sets bit 35 ("don't ask the parent") on receivers that are visible themselves and
// calls MA's own dispatcher. For a key entry it first runs MA's rebuild of the bar's grid (stale
// after a show load with the bar hidden; Windows only). Context:
// c[-15] bar refresh slot (refresh entry: c[-4] = 0), c[-14] key code offset, c[-13] VirtualKey* offset,
// c[-12] IsVisible slot, c[-11] control list offset, c[-10] PresetEncoderControl vtable, c[-9] Rebuild
// (0 = no rebuild), c[-8] calls done, c[-7] flags offset, c[-6] list offset, c[-5] registry offset,
// c[-4] dispatcher slot, c[-3] Pult, c[-2] calls started.
//
// cp_colors: LED colours of executors / special executors, MA's own way. c[-2] = job:
// j[0] &Root global, j[1] children offset, j[2] count offset, j[3] playback object slot, j[4] LED colour slot,
// j[5] item count (<= 64), j[6] done, j[7] started, j[8] MA's default LED colour function (the only one
// called: overrides such as MasterGrand's need a console LED context), items at j[10 + 10*i]: expected
// vtable, depth, 8 indices (0-based child indices from Root); results at j[650 + i]: bit 32 = executor
// exists, bit 33 = has an object, bit 34 = colour unknown (override), low 32 bits = colour (ABGR, RGB LED).
//
// cp_touch: the white touch frame around executors whose fader is touched, the bit set a console fader
// touch sets (ExecutorKeyStatus; the executor display draws it). Writes only those bits, only into the live
// ExecutorKeyStatus (vtable checked), and only on MA's UI thread, which owns it. c[-2] = t: t[0] &global,
// t[1] its vtable, t[2] bit set offset, t[3] bits, t[4] done, t[5] started; from t[8] one byte per bit
// "touched", then one byte per bit "to clear". Idempotent: running late or twice does no harm.
//
// cp_hwkey: an executor button (executor key, X key) pressed or released, as a console sends it: calls MA's
// hardware key step exactly as MA's own key input does (MA then queues the entry itself). Only after checking
// every object by its vtable, and not while MA holds hardware keys back. c[-2] = j: j[0] &Root global, j[1]
// &Pult global, j[2] Root vtable, j[3] Pult vtable, j[4] command line offset in the Pult, j[5] BigCmdline vtable,
// j[6] started, j[7] done, j[8] key entry (Windows) or button template (macOS), j[9] HWKeyEntry vtable, j[10] the
// step, j[11] result (0 ok, else what did not match; the entry is then dropped), j[12] &hold flag (Windows) or
// the offset of MA's key capture hook in Root (macOS), j[13] 0 = Step(Root, entry, Pult, BigCmdline) (Windows),
// 1 = Step(Root, template, Pult, BigCmdline, station 0) (macOS).
const cm = new CModule(`
#include <stdint.h>
#define SHIFT ${SHIFT}
typedef void (*disp_t)(void *, void *);
typedef uint8_t (*vis_t)(void *, uint8_t);
typedef void * (*get_t)(void *);
typedef void (*pre_t)(void *, void *, int);
typedef void (*one_t)(void *);
typedef void (*col_t)(void *, void *);
typedef void (*step_t)(void *, void *, void *, void *);
typedef void (*step5_t)(void *, void *, void *, void *, uint32_t);
#define VISMASK 0x10040000000001ULL
#define NOPARENT 0x800000000ULL
#define FLAGS(o) (*(volatile uint64_t *)((char *)(o) + fo))
#define PTR(o, off) (*(char **)((char *)(o) + (off)))
#define VF(o, off) ((*(void ***)(o))[(off) / 8])
uint8_t cp_exec(void * entry, void * arg) {
  uint64_t * vt = *(uint64_t **)entry;
  uint64_t * c = vt - SHIFT;
  uint64_t slot = c[-4], fo = c[-7];
  char * p = (char *)c[-3];
  void * objs[16]; int n = 0, i; void ** node; char * reg;
  if (!p) return 1;
  c[-2]++;
  reg = PTR(p, c[-5]);
  for (node = reg ? (void **)PTR(reg, c[-6]) : 0; node && n < 16; node = (void **)PTR(node, 0x18)) {
    void * o = node[0];
    uint64_t f = FLAGS(o);
    if ((f & VISMASK) != VISMASK || (f & NOPARENT)) continue;
    if (c[-9] && !((vis_t)VF(o, c[-12]))(o, 1)) {
      char * vk = PTR(entry, c[-13]);
      uint32_t type = vk ? *(uint32_t *)(vk + c[-14]) - 0x54 : 0;
      if (type >= 5 && type <= 14) {
        void ** cl = (void **)PTR(o, c[-11] + type * 0x20);
        for (; cl; cl = (void **)PTR(cl, 0x18)) {
          char * ctl = (char *)cl[0], * g, * d, * h; void * a;
          if (*(uint64_t *)ctl != c[-10] || !(g = PTR(ctl, 0xd18)) || !(g = PTR(g, 0x518)) || !(d = PTR(g, 0xad8))) continue;
          if (!(g = PTR(d, 0x50)) || !(h = PTR(g, 0xae8))) continue;
          a = ((get_t)VF(d, 0xf08))(d);
          *(uint8_t *)(d + 0xd0) = 1;
          ((pre_t)VF(h, 0x50))(h, a, 0);
          if (*(uint8_t *)(d + 0xd0)) { *(uint8_t *)(d + 0xd0) = 0; ((disp_t)c[-9])(g, a); }
          if (!*(uint8_t *)(d + 0xd0)) ((one_t)VF(h, 0xc8))(h);
          *(uint8_t *)(d + 0xd1) = 0;
        }
      }
    }
    FLAGS(o) = f | NOPARENT; objs[n++] = o;
  }
  if (slot) ((disp_t)VF(p, slot))(p, entry);
  else for (i = 0; i < n; i++)
    { FLAGS(objs[i]) &= ~NOPARENT; if (!((vis_t)VF(objs[i], c[-12]))(objs[i], 1)) { FLAGS(objs[i]) |= NOPARENT; ((one_t)VF(objs[i], c[-15]))(objs[i]); } }
  reg = PTR(p, c[-5]);
  for (node = reg ? (void **)PTR(reg, c[-6]) : 0; node; node = (void **)PTR(node, 0x18))
    for (i = 0; i < n; i++) if (objs[i] == node[0]) FLAGS(objs[i]) &= ~NOPARENT;
  c[-8]++;
  return 1;
}
uint8_t cp_colors(void * entry, void * arg) {
  uint64_t * vt = *(uint64_t **)entry;
  uint64_t * j = (uint64_t *)(vt - SHIFT)[-2];
  uint64_t i, k, n;
  uint32_t ctx[8];
  if (!j) return 1;
  j[7]++;
  n = j[5] > 64 ? 64 : j[5];
  for (i = 0; i < n; i++) {
    uint64_t * it = j + 10 + 10 * i, r = 0, d = it[1] > 8 ? 8 : it[1];
    char * o = *(char **)j[0];
    for (k = 0; o && k < d; k++) {
      char ** ch = *(char ***)(o + j[1]);
      uint32_t cnt = *(uint32_t *)(o + j[2]);
      o = (ch && it[2 + k] < cnt) ? ch[it[2 + k]] : 0;
    }
    if (o && *(uint64_t *)o == it[0]) {
      void * ob = ((get_t)VF(o, j[3]))(o);
      r = 1ULL << 32;
      if (ob && (uint64_t)VF(ob, j[4]) != j[8]) r |= (1ULL << 33) | (1ULL << 34);
      else if (ob) {
        for (k = 0; k < 8; k++) ctx[k] = 0;
        ((uint8_t *)ctx)[0x10] = 1;
        ctx[5] = 0xff000000;
        ((col_t)VF(ob, j[4]))(ob, ctx);
        r |= (1ULL << 33) | ctx[5];
      }
    }
    j[650 + i] = r;
  }
  j[6]++;
  return 1;
}
uint8_t cp_touch(void * entry, void * arg) {
  uint64_t * vt = *(uint64_t **)entry;
  uint64_t * t = (uint64_t *)(vt - SHIFT)[-2];
  uint8_t * want, * clr, * set, m;
  uint64_t i, n;
  char * ks;
  if (!t) return 1;
  t[5]++;
  ks = *(char **)t[0];
  n = t[3] > 448 ? 448 : t[3];
  want = (uint8_t *)(t + 8); clr = want + n;
  if (ks && !((uint64_t)ks & 7) && *(uint64_t *)ks == t[1]) {
    set = (uint8_t *)(ks + t[2]);
    for (i = 0; i < n; i++) {
      m = (uint8_t)(1 << (i & 7));
      if (want[i]) set[i >> 3] |= m;
      else if (clr[i]) { set[i >> 3] &= (uint8_t)~m; clr[i] = 0; }
    }
  }
  t[4]++;
  return 1;
}
uint8_t cp_hwkey(void * entry, void * arg) {
  uint64_t * vt = *(uint64_t **)entry;
  uint64_t * j = (uint64_t *)(vt - SHIFT)[-2];
  char * root, * pult, * big, * ke;
  if (!j) return 1;
  j[6]++;
  root = *(char **)j[0]; pult = *(char **)j[1]; ke = (char *)j[8];
  j[8] = 0;
  if (!root || ((uint64_t)root & 7) || *(uint64_t *)root != j[2]) j[11] = 1;
  else if (!pult || ((uint64_t)pult & 7) || *(uint64_t *)pult != j[3]) j[11] = 2;
  else if (!(big = *(char **)(pult + j[4])) || (((uint64_t)big - 0x78) & 7) || *(uint64_t *)(big - 0x78) != j[5]) j[11] = 3;
  else if (j[13]) {
    if (!ke || !*(char **)ke) j[11] = 4;
    else if (*(void * volatile *)(root + j[12])) j[11] = 5;
    else { j[11] = 0; ((step5_t)j[10])(root, ke, pult, big - 0x78, 0); }
  }
  else if (!ke || *(uint64_t *)ke != j[9]) j[11] = 4;
  else if (*(volatile uint8_t *)j[12]) j[11] = 5;
  else { j[11] = 0; ((step_t)j[10])(root, ke, pult, big - 0x78); }
  j[7]++;
  return 1;
}
void cp_end(void) {}
`);

// ---- memory that is never freed: the code copy, and the agent's own data (vtable copies, jobs, button records) ----
const CODE_SIZE = 0x4000, DATA_SIZE = 0x20000;
let code = null, data = null, execOk = false, dataNext = 0, colorsOff = 0, touchOff = 0, hwkeyOff = 0;
function pic(start, end) {   // is the code position independent (no absolute or pc-relative reference outside it)?
  for (let a = start; a.compare(end) < 0;) {
    const ins = Instruction.parse(a);
    const mn = ins.mnemonic;
    if (DARWIN) {
      if (mn === 'adr' || mn === 'adrp') return false;
      if (mn.startsWith('ldr') && ins.operands.some(o => o.type === 'imm') && ins.operands.length === 2) return false;
      if (/^(b|bl|b\..*|cbz|cbnz|tbz|tbnz)$/.test(mn)) {
        const op = ins.operands[ins.operands.length - 1];
        if (op && op.type === 'imm') {
          const t = ptr(op.value);
          if (t.compare(start) < 0 || t.compare(end) >= 0) return false;
        }
      }
    } else {
      if (ins.opStr.indexOf('rip') >= 0) return false;
      if ((mn === 'call' || mn[0] === 'j') && ins.operands.length && ins.operands[0].type === 'imm') {
        const t = ptr(ins.operands[0].value);
        if (t.compare(start) < 0 || t.compare(end) >= 0) return false;
      }
    }
    a = ins.next;
  }
  return true;
}
if (compatible) {
  const n = cm.cp_end.sub(cm.cp_exec).toInt32();
  colorsOff = cm.cp_colors.sub(cm.cp_exec).toInt32();
  touchOff = cm.cp_touch.sub(cm.cp_exec).toInt32();
  hwkeyOff = cm.cp_hwkey.sub(cm.cp_exec).toInt32();
  execOk = n > 0 && n < (DARWIN ? CODE_SIZE : 0x2000) && colorsOff > 0 && colorsOff < touchOff && touchOff < hwkeyOff && hwkeyOff < n;
  try { execOk = execOk && pic(cm.cp_exec, cm.cp_end); } catch (e) { execOk = false; }
  if (execOk && DARWIN) {
    // MAP_JIT (grandMA3 has the allow-jit entitlement): writable only to this thread while it copies
    const mmap = new NativeFunction(Module.getGlobalExportByName('mmap'), 'pointer', ['pointer', 'size_t', 'int', 'int', 'int', 'int64']);
    const jitWrite = new NativeFunction(Module.getGlobalExportByName('pthread_jit_write_protect_np'), 'void', ['int']);
    const icache = new NativeFunction(Module.getGlobalExportByName('sys_icache_invalidate'), 'void', ['pointer', 'size_t']);
    const MAP_FAILED = ptr('0xffffffffffffffff');
    code = mmap(NULL, CODE_SIZE, 7, 0x1802, -1, 0);          // RWX, MAP_PRIVATE | MAP_ANON | MAP_JIT
    data = mmap(NULL, DATA_SIZE, 3, 0x1002, -1, 0);          // RW
    if (code.equals(MAP_FAILED) || data.equals(MAP_FAILED)) execOk = false;
    else {
      jitWrite(0);
      try { Memory.copy(code, cm.cp_exec, n); } finally { jitWrite(1); }
      icache(code, n);
    }
  } else if (execOk) {
    const VirtualAlloc = new NativeFunction(Process.getModuleByName('kernel32.dll').getExportByName('VirtualAlloc'),
      'pointer', ['pointer', 'size_t', 'uint32', 'uint32']);
    code = VirtualAlloc(NULL, DATA_SIZE, 0x3000, 0x40);
    if (code.isNull()) execOk = false;
    else { Memory.copy(code, cm.cp_exec, n); data = code; dataNext = 0x2000; }
  }
}
function permAlloc(size) {   // zeroed (fresh mapping), never freed
  if (dataNext + size > DATA_SIZE) throw new Error('agent memory full');
  const m = data.add(dataNext); dataNext += (size + 15) & ~15; return m;
}
// a copy of an entry vtable with `words` context words below its header (RTTI locator, or offset-to-top + typeinfo)
// and the Execute slot pointing at `fn`
function copyVt(realRva, words, fn) {
  const hdr = SHIFT + 1;
  const m = permAlloc(8 * (words + hdr + 32));
  Memory.copy(m.add(8 * words), rel(realRva).sub(8 * hdr), 8 * (hdr + 32));
  const vt = m.add(8 * (words + hdr));
  vt.add(8 * P.execSlot).writePointer(fn);
  return vt;
}
function ctx(vt, k) { return vt.sub(8 * (k + SHIFT)); }   // address of c[-k]

let pult = null;
function rp(p) { try { return p.readPointer(); } catch { return null; } }
function ok(p) { return p !== null && !p.isNull() && p.and(7).isNull() && p.compare(ptr(0x10000)) > 0; }
function ready() {
  if (!compatible) return false;
  const p = rp(rel(P.pultGlobal));
  pult = ok(p) && rp(p) !== null && rp(p).equals(rel(P.pultVt)) ? p : null;
  return pult !== null;
}

// vtable copies whose Execute is cp_exec
const vts = {};
function execVt(realRva, slot) {
  if (!execOk) return null;
  const id = realRva + ':' + slot;
  if (!vts[id]) {
    const isKey = realRva === P.vtKey;
    const vt = copyVt(realRva, 14, code);
    const vals = [P.refresh, P.keyCode, P.button + 8, P.vis, P.ctlList, P.ctlVt ? rel(P.ctlVt) : 0,
                  isKey && P.rebuild ? rel(P.rebuild) : 0, 0, P.flags, P.list, P.registry, slot, 0, 0];   // c[-15] .. c[-2]
    vals.forEach((v, i) => ctx(vt, 15 - i).writePointer(ptr(v)));
    vts[id] = vt;
  }
  ctx(vts[id], 3).writePointer(pult);
  return vts[id];
}
let colorVt = null, colorJob = null;
function colorsVt() {
  if (!execOk) return null;
  if (!colorVt) {
    colorVt = copyVt(P.vtEnc, 1, code.add(colorsOff));
    colorJob = permAlloc(8 * (650 + 64));
    ctx(colorVt, 2).writePointer(colorJob);
  }
  return colorVt;
}
let touchVt = null, touchCtx = null;
function touchVtable() {
  if (!execOk || !touchFits) return null;
  if (!touchVt) {
    touchVt = copyVt(P.vtEnc, 1, code.add(touchOff));
    touchCtx = permAlloc(8 * 8 + 2 * P.touchBits);   // a fresh mapping: already zero
    touchCtx.writePointer(rel(P.keyStatus));
    touchCtx.add(8).writePointer(rel(P.vtKeyStatus));
    touchCtx.add(16).writeU64(P.touchSet);
    touchCtx.add(24).writeU64(P.touchBits);
    ctx(touchVt, 2).writePointer(touchCtx);
  }
  return touchVt;
}

// an encoder entry used only to run agent code on MA's UI thread (its Execute is one of the cp_ functions)
function carrier(vt) {
  const e = allocEnc();
  if (e.isNull()) return null;
  for (let o = 0; o < P.sizeEnc; o += 8) e.add(o).writeU64(0);
  e.writePointer(vt);
  e.add(0x40).writeU32(7);
  e.add(0x60).writeS64(-1);
  e.add(0x68).writeU8(1);
  e.add(P.enc.type).writeU8(5);
  return e;
}
// is an encoder bar receiver visible with all its parents? (same test as MA's IsVisible)
const VIS = uint64('0x10040000000001');
function barShown() {
  try {
    for (let n = pult.add(P.registry).readPointer().add(P.list).readPointer(), i = 0; !n.isNull() && i < 16; n = n.add(0x18).readPointer(), i++) {
      let o = n.readPointer(), d = 0;
      for (; d < 24; d++) {
        const f = o.add(P.flags).readU64();
        if (!f.and(VIS).equals(VIS)) break;
        if (!f.and(uint64('0x800000000')).equals(0)) return true;
        o = o.add(0x50).readPointer();
        if (o.isNull()) return true;
      }
    }
  } catch { /* registry changing: treat as hidden */ }
  return false;
}
// route: 'plain' = MA's own Execute; 'bar' = encoder bar events: plain while the bar is shown,
// cp_exec while it is hidden
function blank(alloc, size, realVt, slot, route) {
  const plain = slot !== 0 && (route === 'plain' || barShown());
  const vt = plain ? rel(realVt) : execVt(realVt, slot);
  if (!vt) { stats.lastError = 'executor unavailable'; return null; }
  const e = alloc();
  if (e.isNull()) { stats.lastError = 'alloc'; return null; }
  for (let o = 0; o < size; o += 8) e.add(o).writeU64(0);
  e.writePointer(vt);
  e.add(0x40).writeU32(7);
  e.add(0x60).writeS64(-1);               // physical button index + executor id: none (a virtual key)
  e.add(0x68).writeU8(1);                 // station display index
  e.add(0x6c).writeS32(-1);
  e.add(0x74).writeS64(-1); e.add(0x7c).writeS32(-1);
  return e;
}
function why0() { return compatible ? 'grandMA3 not ready' : 'unsupported grandMA3 build: ' + why; }

// type: Enums.EncoderType (0 WheelMaster, 5 Inside1, 6 Outside1, ... 14 Outside5, 16 Executor); res: detents
// per turn. An executor knob (type 16) names its executor like the console driver does: +0x60 = executor - 101,
// or +0x64 = special executor - 1 (MA resolves it in HWEncoderEntry::Execute).
function postTurn(type, clicks, res, pressed, exec, special) {
  if (!ready()) { stats.lastError = why0(); return false; }
  const dual = type >= 5 && type <= 14;
  const e = blank(allocEnc, P.sizeEnc, P.vtEnc, P.dispEnc, dual ? 'bar' : 'plain'); if (!e) return false;
  const E = P.enc;
  e.add(E.type).writeU8(type); e.add(E.clicks).writeS32(clicks); e.add(E.res).writeS32(res);
  if (E.pressedBytes === 2) e.add(E.pressed).writeU16(pressed ? 1 : 0); else e.add(E.pressed).writeU32(pressed ? 1 : 0);
  if (exec > 0) e.add(0x60).writeS32(exec - 101);
  if (special > 0) e.add(0x64).writeS32(special - 1);
  post(pult, e); stats.posted++;
  return true;
}
function virtualKey(code) {
  const vk = rel(P.root).readPointer().add(P.keys).readPointer().add(P.keyTable + code * 8).readPointer();
  return vk.isNull() || vk.add(P.keyCode).readS32() !== code ? null : vk;
}
// code: Enums.VirtualKeyCode; state 1 press, 0 release, 3 double press, 4 release after the encoder turned while held.
// Fields as MA's own HWKeyEntry constructor fills them for a key without a physical button:
// +0x60 button index -1, +0x64 special executor -1, +0x85 "MA held" 0 (MA keeps its own MA key state).
// Executor keys and X keys are executor buttons (postButton).
function postKey(code, state) {
  if (!ready()) { stats.lastError = why0(); return false; }
  const vk = virtualKey(code);
  if (!vk) { stats.lastError = 'no virtual key ' + code; return false; }
  const encKey = code >= 89 && code <= 98;
  const e = blank(allocKey, P.sizeKey, P.vtKey, P.dispKey, encKey ? 'bar' : 'plain'); if (!e) return false;
  e.add(0x30).writePointer(vk); e.add(0x40).writeU32(state);
  e.add(0x98).writeS64(-1);
  post(pult, e); stats.posted++;
  return true;
}
// MA refreshes a hidden encoder bar (targets, LEDs) only on the next event: do just that refresh
function postRefresh() {
  if (!ready()) return false;
  const e = blank(allocEnc, P.sizeEnc, P.vtEnc, 0, 'bar'); if (!e) return false;
  e.add(P.enc.type).writeU8(5);
  post(pult, e);
  return true;
}
// The white touch frame: bit = executor - 101, or 390 + special executor - 1 (the executor display's index).
// MA makes the change on its UI thread (cp_touch).
const touched = new Set();
function postTouches(list) {
  if (!ready()) { stats.lastError = why0(); return false; }
  if (!touchVtable()) { stats.lastError = 'touch frame not available in this grandMA3 build'; return false; }
  for (const [bit, on] of list) {
    if (!(bit >= 0 && bit < P.touchBits)) { stats.lastError = 'no executor ' + bit; return false; }
    if (on) { touchCtx.add(64 + bit).writeU8(1); touched.add(bit); }
    else { touchCtx.add(64 + bit).writeU8(0); touchCtx.add(64 + P.touchBits + bit).writeU8(1); touched.delete(bit); }
  }
  const e = carrier(touchVt);
  if (!e) { stats.lastError = 'alloc'; return false; }
  post(pult, e); stats.posted++;
  return true;
}
// Executor buttons. Each button (VirtualKeyCode + executor) has a record like MA's own physical button records:
// MA's key step keeps there whether the press went to the executor (2) or to the command line (1), so the
// release goes the same way, and clears it on the release. Records live in agent memory that is never freed.
// The step runs on MA's UI thread (cp_hwkey), from one of a ring of carrier entries.
// Record: +0xd0 key code, +0xd8 physical button index (macOS: the step takes the executor from it: executor - 101;
// Windows: -1, the entry names its executor), +0xdc special executor -1, +0xe8 the step's decision, +0xe9 0.
const HW_SLOTS = 16;
const hwSlots = [], buttons = {}, buttonsDown = new Map();
let hwNext = 0;
function hwSlot() {
  if (!hwSlots.length) {
    for (let i = 0; i < HW_SLOTS; i++) {
      const j = permAlloc(8 * 16), tmpl = permAlloc(0x30);
      const vt = copyVt(P.vtEnc, 1, code.add(hwkeyOff));
      ctx(vt, 2).writePointer(j);
      j.writePointer(rel(P.root)); j.add(8).writePointer(rel(P.pultGlobal));
      j.add(24).writePointer(rel(P.pultVt)); j.add(32).writeU64(P.cmdline);
      j.add(72).writePointer(rel(P.vtKey)); j.add(80).writePointer(rel(P.hwStep));
      if (P.hwMode === 'template') { j.add(96).writeU64(P.hwHoldRoot); j.add(104).writeU64(1); }
      else j.add(96).writePointer(rel(P.hwHold));
      hwSlots.push({ vt, j, tmpl, posted: 0 });
    }
  }
  const s = hwSlots[hwNext];
  if (s.j.add(56).readU64().toNumber() !== s.posted) return null;   // its last press has not run yet (MA busy)
  hwNext = (hwNext + 1) % HW_SLOTS;
  return s;
}
function button(code, exec) {
  const id = code + ':' + exec;
  if (!buttons[id]) {
    const b = permAlloc(0x100);   // zeroed: +0xe8 the step's decision, +0xe9 0
    b.add(0xd0).writeS32(code); b.add(0xd8).writeS32(P.hwMode === 'template' ? exec - 101 : -1); b.add(0xdc).writeS32(-1);
    buttons[id] = b;
  }
  return buttons[id];
}
function held() {   // MA holds hardware keys back (Windows: a flag; macOS: a dialog captures the keys)
  if (P.hwMode === 'template') return !rel(P.root).readPointer().add(P.hwHoldRoot).readPointer().isNull();
  return rel(P.hwHold).readU8() !== 0;
}
// code: VirtualKeyCode EXEC (35) for an executor key, X1..X16 for an X key; exec: its executor (101..499);
// state 1 press, 0 release
function postButton(code, state, exec) {
  if (!ready()) { stats.lastError = why0(); return false; }
  if (!execOk || !hwFits) { stats.lastError = 'executor keys not available in this grandMA3 build'; return false; }
  if (!(exec >= 101 && exec <= 499)) { stats.lastError = 'no executor ' + exec; return false; }
  if (held()) { stats.lastError = 'grandMA3 is holding hardware keys back'; return false; }
  const root = rel(P.root).readPointer();
  const big = pult.add(P.cmdline).readPointer().sub(0x78);
  if (className(big) !== P.names.big) { stats.lastError = 'grandMA3 command line not found'; return false; }
  const vk = virtualKey(code);
  if (!vk) { stats.lastError = 'no virtual key ' + code; return false; }
  const slot = hwSlot();
  if (!slot) { stats.lastError = 'grandMA3 is busy'; return false; }
  let what;
  if (P.hwMode === 'template') {
    // the step's button template: record, VirtualKey, station (none), state, time
    const t = slot.tmpl;
    t.writePointer(button(code, exec)); t.add(8).writePointer(vk); t.add(16).writePointer(NULL);
    t.add(24).writeU64(state); t.add(32).writeU64(0);
    what = t;
  } else {
    const e = allocKey();
    if (e.isNull()) { stats.lastError = 'alloc'; return false; }
    for (let o = 0; o < P.sizeKey; o += 8) e.add(o).writeU64(0);
    e.writePointer(rel(P.vtKey));
    // as postKey, plus the button record and its executor (+0x60 = executor - 101)
    e.add(0x60).writeS32(exec - 101); e.add(0x64).writeS32(-1);
    e.add(0x68).writeU8(1); e.add(0x6c).writeS32(-1);
    e.add(0x74).writeS64(-1); e.add(0x7c).writeS32(-1);
    e.add(P.button).writePointer(button(code, exec));
    e.add(0x30).writePointer(vk); e.add(0x40).writeU32(state); e.add(0x98).writeS64(-1);
    what = e;
  }
  const c = carrier(slot.vt);
  if (!c) { stats.lastError = 'alloc'; return false; }   // e is not MA's yet: a small leak, never a crash
  const j = slot.j;
  j.add(16).writePointer(root.readPointer()); j.add(40).writePointer(big.readPointer());
  j.add(64).writePointer(what);
  slot.posted++;
  post(pult, c); stats.posted++;
  const id = code + ':' + exec;
  if (state) buttonsDown.set(id, [code, exec]); else buttonsDown.delete(id);
  return true;
}
function abgr2rgb(v) { return ((v & 0xff) << 16) | (v & 0xff00) | ((v >>> 16) & 0xff); }
// the colours MA gives the console's dual encoder LEDs: inner1, outer1, ... outer5, 0xRRGGBB (0 = off)
function encoderLeds() {
  if (!ready()) return null;
  const c = pult.add(P.cmdline).readPointer();
  if (c.isNull()) return null;
  const a = c.sub(0x78).add(P.led), out = [];
  for (let i = 0; i < 10; i++) out.push(abgr2rgb(a.add(i * 4).readU32()));
  return out;
}

// What grandMA3's key LEDs would show (the app turns it into backlights): the key handler's bit sets
// {pressed: VirtualKeyCodes held down (from any source), active: function tokens that are on (Highlight, ...)}
function bitset(p) {
  const n = p.readU64().toNumber(), d = p.add(8).readPointer();
  if (n < 64 || n > 1024 || d.isNull()) return null;
  const bytes = new Uint8Array(d.readByteArray(Math.ceil(n / 8))), out = [];
  for (let i = 0; i < n; i++) if (bytes[i >> 3] & (1 << (i & 7))) out.push(i);
  return out;
}
function keyStates() {
  if (!ready()) return null;
  const c = pult.add(P.cmdline).readPointer();
  if (c.isNull()) return null;
  const k = c.sub(0x78).add(P.keyCtx);
  try {
    const pressed = bitset(k.add(P.pressedSet)), active = bitset(k.add(P.activeSet));
    return pressed && active ? { pressed, active } : null;
  } catch (e) { return null; }
}

// items: [{path: [1-based child indices from Root], kind: 'exec'|'special'}] -> per item null (no such
// executor), 0 (executor without object), -1 (object with its own LED logic, not read) or 0xRRGGBB
// (MA's colour for an RGB LED of that executor: the object's appearance or type colour, half when off)
let colorBusy = false;
function executorColors(items) {
  return new Promise((resolve) => {
    if (!ready() || !colorsVt()) { resolve(null); return; }
    if (colorBusy) { resolve(null); return; }
    const j = colorJob, n = Math.min(items.length, 64);
    j.writePointer(rel(P.root));
    j.add(8).writeU64(P.children); j.add(16).writeU64(P.count);
    j.add(24).writeU64(P.playObj); j.add(32).writeU64(P.ledColor); j.add(64).writePointer(rel(P.defaultLed));
    for (let i = 0; i < n; i++) {
      const it = j.add((10 + 10 * i) * 8), path = items[i].path.slice(0, 8);
      it.writePointer(rel(items[i].kind === 'special' ? P.vtSpecialExec : P.vtExec));
      it.add(8).writeU64(path.length);
      for (let k = 0; k < 8; k++) it.add((2 + k) * 8).writeU64(k < path.length ? Math.max(0, path[k] - 1) : 0);
    }
    j.add(40).writeU64(n);
    const before = j.add(48).readU64().toNumber();
    const e = carrier(colorVt);
    if (!e) { resolve(null); return; }
    colorBusy = true;
    post(pult, e);
    const t0 = Date.now();
    const poll = () => {
      if (j.add(48).readU64().toNumber() !== before) {
        colorBusy = false;
        const out = [];
        for (let i = 0; i < n; i++) {
          const r = j.add((650 + i) * 8).readU64();
          const hi = r.shr(32).toNumber(), lo = r.and(0xffffffff).toNumber();
          out.push(!(hi & 1) ? null : !(hi & 2) ? 0 : (hi & 4) ? -1 : abgr2rgb(lo));
        }
        resolve(out);
      } else if (Date.now() - t0 > 1000) {
        colorBusy = false;   // MA busy (modal dialog?); the job buffer is reused only after it ran
        resolve(null);
      } else setTimeout(poll, 4);
    };
    setTimeout(poll, 2);
  });
}

// macOS: Frida's agent redirects two system functions (libunwind, libdyld: its "unwind sitter") into its own code
// and does not take the redirects out again when it is unloaded, so grandMA3's next C++ exception would jump into
// freed memory. OpenMidiEncoders reads the original bytes in its own process (same shared cache, same addresses) and
// this puts them back right after loading: every redirect is gone before grandMA3 could depend on it, however the
// session ends. Only code that starts with one of Frida's redirects (below) is replaced.
// Frida's two redirect forms: ldr x16|x17, #lit ; br x16|x17  or  adrp x16|x17, page ; br x16|x17
function isRedirect(at) {
  const first = at.readU32(), second = at.add(4).readU32(), reg = first & 0x1f;
  if ((reg !== 16 && reg !== 17) || second !== ((0xd61f0000 | (reg << 5)) >>> 0)) return false;
  return ((first & 0xff000000) >>> 0) === 0x58000000 || ((first & 0x9f000000) >>> 0) === 0x90000000;
}
function restoreCode(items) {
  if (!DARWIN) return [];
  const done = [];
  for (const it of items || []) {
    try {
      const at = ptr(it.address), orig = it.original;
      if (!/^[0-9a-f]+$/.test(orig) || orig.length < 32 || orig.length > 64) continue;
      const n = orig.length / 2;
      if (!isRedirect(at)) continue;                   // not (or no longer) Frida's redirect: leave it
      const bytes = orig.match(/../g).map(b => parseInt(b, 16));
      Memory.patchCode(at, n, (w) => { w.writeByteArray(bytes); });
      done.push(it.address);
    } catch (e) { /* not mapped / not writable: leave it */ }
  }
  return done;
}

rpc.exports = {
  restoreCode(items) { return restoreCode(items); },
  status() {
    const r = ready();
    return { compatible, version, why, ready: r, executor: execOk, touch: execOk && touchFits, execKeys: execOk && hwFits,
             platform: DARWIN ? 'darwin' : 'windows', barShown: r ? barShown() : null, stats };
  },
  // [['k', code, state] | ['t', type, clicks, resolution, pressed, executor, special] | ['f', bit, on] |
  //  ['x', code, state, executor] (executor button: executor key or X key)]
  // -> 'ok' or the error
  events(list) {
    if (!compatible) return 'unsupported grandMA3 build: ' + why;
    let good = true;
    const touches = [];
    for (const e of list) {
      if (e[0] === 't') good = postTurn(e[1] | 0, e[2] | 0, e[3] || 24, !!e[4], e[5] | 0, e[6] | 0) && good;
      else if (e[0] === 'k') good = postKey(e[1] | 0, e[2] | 0) && good;
      else if (e[0] === 'f') touches.push([e[1] | 0, !!e[2]]);
      else if (e[0] === 'x') good = postButton(e[1] | 0, e[2] | 0, e[3] | 0) && good;
    }
    if (touches.length) good = postTouches(touches) && good;
    return good ? 'ok' : stats.lastError;
  },
  // unloaded (OpenMidiEncoders quit or let go of grandMA3): no frame stays behind, no executor key stays held
  dispose() {
    try { if (touched.size) postTouches(Array.from(touched, b => [b, false])); } catch (e) { /* MA quitting */ }
    try { for (const [code, exec] of Array.from(buttonsDown.values())) postButton(code, 0, exec); } catch (e) { /* MA quitting */ }
  },
  // dual encoder LED colours; asks MA to refresh a hidden bar so the next call is current
  encoderLeds() { const l = encoderLeds(); if (l) postRefresh(); return l; },
  keyStates() { return keyStates(); },
  executorColors(items) { return executorColors(items); },
};
