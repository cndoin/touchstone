#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""stability_test.py —— 工程一致性 / 稳定性测试（发版前跑）。

与另外两个测试脚本的分工：

  - selftest.py        = 快速冒烟（92 项，正常路径 + 关键失败路径），秒级
  - robustness_test.py = 深度健壮性（70 项，边界 / 异常 / 编码 / 性能 / 幂等）
  - **stability_test.py = 工程一致性**（编译 / 幂等 / 并发 / fuzz / 环境 /
                         文档与版本一致性 / 资产合法性 / 安装目录同步）

前两个回答"脚本能不能跑对"，这一个回答"整个技能包有没有烂掉"——
比如某个 hook 被改出语法错误、文档里写的版本号和 VERSION 文件不一致、
文档引用的文件其实不存在、工作区改了没同步到安装目录。

核心断言：
  1. 任何 .py 都能编译（防止"改完没跑就发版"）
  2. 同样输入跑 N 次结果完全一致；并发写不产出损坏 JSON
  3. 垃圾输入 / 垃圾 stdin 下不出现 Traceback
  4. 非 UTF-8 环境、离线、只读目录、非 ASCII 路径都不崩
  5. 文档与代码不脱节（版本号、铁律条数、测试条数、引用的文件路径）
  6. 工作区与安装目录逐字节一致（忘了同步就报警）

用法：
  python scripts/stability_test.py
  python scripts/stability_test.py --json
  python scripts/stability_test.py --no-install-check   # 跳过安装目录比对

环境变量：
  TOUCHSTONE_INSTALLED   安装目录路径；不存在时 G 组自动跳过

退出码：0=全部通过 1=存在失败 3=用法错误
设计：只用标准库，离线可跑；临时文件全部落在系统临时目录。
"""

import filecmp
import glob
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable


def _force_utf8():
    """Windows 控制台默认 GBK，直接 print 中文会 UnicodeEncodeError。

    这里独立于 _common 实现一份，避免测试脚本依赖被测代码。
    """
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# 允许出现的退出码：0 通过 / 1 存在未验证或失败 / 2 有未验证项 / 3 用法错误
OK_CODES = (0, 1, 2, 3)

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
          "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12}

results = []
tmp = None


def rec(group, name, ok, detail=""):
    results.append((group, name, bool(ok), detail))
    if not ok:
        sys.stdout.write("FAIL [%s] %s :: %s\n" % (group, name, detail))


def run(args, cwd=None, env=None, timeout=180, stdin_data=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    try:
        p = subprocess.run([PY] + args, cwd=cwd, env=e, input=stdin_data,
                           capture_output=True, timeout=timeout)
        # 故意用 replace：模拟管道里出现非 UTF-8 字节的场景
        return (p.returncode,
                p.stdout.decode("utf-8", "replace"),
                p.stderr.decode("utf-8", "replace"))
    except subprocess.TimeoutExpired:
        return "TIMEOUT", "", ""


def S(*p):
    return os.path.join(HERE, *p)


def section(text, heading_re):
    """截取从 heading_re 匹配到的标题开始、到下一个同级标题为止的正文。"""
    m = re.search(heading_re, text, re.M)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"^##\s+", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


# ---------------------------------------------------------------------------
# A · 编译与入口
# ---------------------------------------------------------------------------
def group_a():
    pys = sorted(glob.glob(os.path.join(HERE, "*.py")))
    pys += sorted(glob.glob(os.path.join(ROOT, "adapters", "*", "hooks", "*.py")))
    for f in pys:
        if os.path.basename(f) == "stability_test.py":
            continue  # 自身正在运行，编译自己没意义
        try:
            py_compile.compile(f, doraise=True, cfile=os.path.join(tmp, "c.pyc"))
            rec("A", "compile %s" % os.path.basename(f), True)
        except Exception as ex:
            rec("A", "compile %s" % os.path.basename(f), False, str(ex))

    for f in sorted(glob.glob(os.path.join(HERE, "*.py"))):
        name = os.path.basename(f)
        if name.startswith("_") or name == "stability_test.py":
            continue
        rc, out, err = run([f, "--help"], cwd=ROOT)
        rec("A", "help %s" % name, rc == 0,
            "rc=%s err=%s" % (rc, (err or "")[:120]))


# ---------------------------------------------------------------------------
# B · 幂等与并发
# ---------------------------------------------------------------------------
def group_b(good_claims):
    sigs = set()
    for _ in range(5):
        rc, out, err = run([S("claim_lint.py"), "--input", good_claims,
                            "--min-level", "L1"])
        sigs.add((rc, out.strip()))
    rec("B", "claim_lint 连续 5 次结果完全一致", len(sigs) == 1, "sigs=%d" % len(sigs))

    sigs = set()
    for _ in range(3):
        rc, out, err = run([S("model_profile.py"), "--model", "deepseek-r1",
                            "--net", "on", "--json"])
        try:
            sigs.add(json.dumps(json.loads(out), sort_keys=True, ensure_ascii=False))
        except Exception:
            sigs.add("UNPARSEABLE:" + out[:80])
    rec("B", "model_profile JSON 3 次一致且可解析", len(sigs) == 1,
        "sigs=%d" % len(sigs))

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(run, [S("hardcheck.py"), "--file", S("claim_lint.py"),
                                "--offline"]) for _ in range(16)]
        rcs = [f.result()[0] for f in futs]
    rec("B", "hardcheck 16 次并发全部返回 0", set(rcs) == {0},
        "rcs=%s" % sorted(set(map(str, rcs))))

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(run, [S("claim_lint.py"), "--input", good_claims,
                                "--min-level", "L1"]) for _ in range(16)]
        rcs = [f.result()[0] for f in futs]
    rec("B", "claim_lint 16 次并发全部返回 0", set(rcs) == {0},
        "rcs=%s" % sorted(set(map(str, rcs))))

    # 并发写账本：不仅 JSON 可读，还必须保留每个成功操作、唯一 ID。
    ledger_dir = os.path.join(tmp, "ledger_race")
    os.makedirs(ledger_dir, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(run, [S("ledger.py"), "add", "--kind", "decision",
                                "--subject", "k%d" % i, "--value", "v%d" % i,
                                "--source", "x#1"], cwd=ledger_dir)
                for i in range(16)]
        outcomes = [f.result() for f in futs]
    rcs = [r[0] for r in outcomes]
    lp = os.path.join(ledger_dir, ".touchstone", "ledger.json")
    entries = []
    parse_error = ""
    try:
        with open(lp, encoding="utf-8") as fh:
            entries = json.load(fh)["entries"]
        complete = (len(entries) == 16 and
                    {e["subject"] for e in entries} == {"k%d" % i for i in range(16)} and
                    {e["id"] for e in entries} == set(range(1, 17)) and
                    {(e["subject"], e["value"]) for e in entries} ==
                    {("k%d" % i, "v%d" % i) for i in range(16)})
    except (OSError, ValueError, KeyError, TypeError) as ex:
        complete = False
        parse_error = str(ex)
    concurrent_add_ok = set(rcs) == {0} and complete
    mixed_ok, mixed_detail = False, "skipped after failed add batch"
    if concurrent_add_ok:
        # The same lock must cover remove and check --fix, or they could still
        # overwrite an add. No command verifier is executed: the stale fact
        # references only an intentionally absent fixture file.
        seeded = run([S("ledger.py"), "add", "--kind", "fact",
                      "--subject", "stale-fixture", "--value", "test",
                      "--verify-file", "intentionally-missing-fixture"], cwd=ledger_dir)
        removed = {e["subject"] for e in entries if e["id"] <= 4}
        additions = {"extra%d" % i for i in range(8)}
        commands = [
            ([S("ledger.py"), "remove", "--id", str(i)], 0) for i in range(1, 5)
        ] + [
            ([S("ledger.py"), "add", "--kind", "fact", "--subject", name,
              "--value", name], 0) for name in sorted(additions)
        ] + [
            ([S("ledger.py"), "check", "--fix"], 1)
        ]
        with ThreadPoolExecutor(max_workers=8) as ex:
            mixed = [ex.submit(run, args, cwd=ledger_dir) for args, _ in commands]
            mixed_outcomes = [f.result() for f in mixed]
        try:
            with open(lp, encoding="utf-8") as fh:
                mixed_entries = json.load(fh)["entries"]
            expected_subjects = ({"k%d" % i for i in range(16)} - removed) | additions | {"stale-fixture"}
            actual_subjects = {e["subject"] for e in mixed_entries}
            ids = {e["id"] for e in mixed_entries}
            stale = [e for e in mixed_entries if e["subject"] == "stale-fixture"]
            mixed_ok = (seeded[0] == 0 and
                        all(r[0] == cmd[1] for r, cmd in zip(mixed_outcomes, commands)) and
                        len(mixed_entries) == len(expected_subjects) == len(ids) and
                        actual_subjects == expected_subjects and
                        len(stale) == 1 and stale[0]["status"] == "stale")
            mixed_detail = "rcs=%s entries=%s" % ([r[0] for r in mixed_outcomes], len(mixed_entries))
        except (OSError, ValueError, KeyError, TypeError) as ex:
            mixed_detail = str(ex)
    rec("B", "ledger 并发 16 写与混合修改记录完整（原子事务）",
        concurrent_add_ok and mixed_ok,
        "rcs=%s entries=%s parse=%s stderr=%s mixed=%s" %
        (sorted(set(map(str, rcs))), len(entries), parse_error,
         [r[2][:200] for r in outcomes if r[0] != 0], mixed_detail))


# ---------------------------------------------------------------------------
# C · 异常输入 fuzz
# ---------------------------------------------------------------------------
def group_c(good_claims):
    JUNK = [
        ("空文件", b""),
        ("纯空白", b"   \n\t\n"),
        ("非法 JSON", b"{not json"),
        ("JSON 顶层数组", b"[1,2,3]"),
        ("JSON 顶层 null", b"null"),
        ("字段类型错乱", b'{"claims": "not-a-list", "risk_level": 123}'),
        ("超长字符串", b'{"answer": "' + b"A" * 200000 + b'"}'),
        ("Unicode 炸弹", '{"answer": "中文​零宽﻿混排😀́e"}'.encode("utf-8")),
        ("控制字符", b'{"answer": "a\x00b\x01c\x7f"}'),
        ("BOM", b"\xef\xbb\xbf" + b'{"answer":"x"}'),
    ]

    for label, payload in JUNK:
        p = os.path.join(tmp, "junk.json")
        with open(p, "wb") as fh:
            fh.write(payload)
        rc, out, err = run([S("claim_lint.py"), "--input", p, "--min-level", "L1"])
        rec("C", "claim_lint 抗垃圾输入：%s" % label,
            rc in OK_CODES and "Traceback" not in (out + err),
            "rc=%s tb=%s" % (rc, ("Traceback" in (out + err))))

        rc, out, err = run([S("hardcheck.py"), "--claims", p, "--offline"])
        rec("C", "hardcheck 抗垃圾输入：%s" % label,
            "Traceback" not in (out + err), "rc=%s" % rc)

    cases = [
        ("不存在的文件", [S("claim_lint.py"), "--input", os.path.join(tmp, "nope.json")]),
        ("目录当文件", [S("claim_lint.py"), "--input", tmp]),
        ("空 --input", [S("claim_lint.py"), "--input", ""]),
        ("非法 level", [S("claim_lint.py"), "--input", good_claims, "--min-level", "L9"]),
        ("hardcheck 无检查项", [S("hardcheck.py")]),
        ("hardcheck 空 cmd", [S("hardcheck.py"), "--cmd", ""]),
        # 注意：这里用 exit 1 而不是任何破坏性命令 —— 测试脚本绝不能带真危险操作
        ("hardcheck 退出码非 0 的 cmd", [S("hardcheck.py"), "--cmd", "exit 1"]),
        ("model_profile 空 model", [S("model_profile.py"), "--model", ""]),
        ("model_profile 非法档位", [S("model_profile.py"), "--model", "x",
                                    "--override-tier", "Z"]),
        ("ledger 无子命令", [S("ledger.py")]),
        ("regression 不存在用例", [S("regression.py"), "--cases",
                                   os.path.join(tmp, "nope.json")]),
        ("verifiers 未知检测器", [S("verifiers.py"), "--check", "__nope__"]),
    ]
    for label, args in cases:
        rc, out, err = run(args, cwd=ROOT)
        rec("C", "异常参数：%s" % label,
            rc != "TIMEOUT" and "Traceback" not in (out + err),
            "rc=%s tb=%s" % (rc, "Traceback" in (out + err)))

    hooks = sorted(glob.glob(os.path.join(ROOT, "adapters", "*", "hooks", "*.py")))
    for h in hooks:
        for label, data in [("空 stdin", b""), ("非法 JSON", b"{oops"),
                            ("非对象 JSON", b"[1,2]"), ("BOM+JSON", b"\xef\xbb\xbf{}")]:
            # cwd 必须指向 tmp：precompact_snapshot 会往 cwd/.touchstone 写快照，
            # 用默认 cwd 会把测试产物写进用户当前目录（真实踩过）。
            rc, out, err = run([h], stdin_data=data, cwd=tmp)
            rec("C", "hook %s / %s" % (os.path.basename(h), label),
                rc != "TIMEOUT" and "Traceback" not in (out + err),
                "rc=%s tb=%s" % (rc, "Traceback" in (out + err)))


# ---------------------------------------------------------------------------
# D · 环境
# ---------------------------------------------------------------------------
def group_d(good_claims):
    rc, out, err = run([S("model_profile.py"), "--model", "gpt-4o-mini",
                        "--net", "off", "--json"],
                       env={"PYTHONIOENCODING": "gbk"})
    ok = False
    if rc == 0:
        try:
            json.loads(out)
            ok = True
        except Exception as ex:
            out = str(ex) + " head=" + out[:80]
    rec("D", "GBK 输出环境下不崩溃且 stdout 仍是合法 JSON", ok,
        "rc=%s head=%s" % (rc, out[:80]))

    rc, out, err = run([S("claim_lint.py"), "--input", good_claims, "--min-level", "L1"],
                       env={"PYTHONIOENCODING": "gbk", "PYTHONUTF8": "0"})
    rec("D", "GBK 环境下 claim_lint 退出码仍为 0", rc == 0,
        "rc=%s err=%s" % (rc, (err or "")[:120]))

    offline_cases = [
        ("hardcheck --offline", [S("hardcheck.py"), "--file", S("claim_lint.py"),
                                 "--offline"]),
        ("dep_guard --offline", [S("dep_guard.py"), "--root", ROOT, "--offline"]),
        ("pipeline 全离线", [S("pipeline.py"), "--root", ROOT,
                             "--checks", os.path.join(ROOT, "assets", "templates",
                                                      "checks-template.json"),
                             "--claims", good_claims, "--level", "L1"]),
    ]
    for label, args in offline_cases:
        rc, out, err = run(args, cwd=ROOT)
        rec("D", "离线可用：%s" % label,
            rc in OK_CODES and "Traceback" not in (out + err), "rc=%s" % rc)

    # 只读目录（Windows 上 chmod 未必生效，生效失败就跳过而不是误报）
    ro_dir = os.path.join(tmp, "readonly")
    os.makedirs(os.path.join(ro_dir, ".touchstone"), exist_ok=True)
    try:
        os.chmod(ro_dir, 0o500)
        rc, out, err = run([S("ledger.py"), "add", "--kind", "decision",
                            "--subject", "x", "--value", "y", "--source", "z#1"],
                           cwd=ro_dir)
        rec("D", "只读目录写入不崩溃（优雅报错）",
            "Traceback" not in (out + err),
            "rc=%s tb=%s" % (rc, "Traceback" in (out + err)))
        os.chmod(ro_dir, 0o700)
    except Exception as ex:
        rec("D", "只读目录写入不崩溃（优雅报错）", True, "skip:%s" % ex)

    uni_dir = os.path.join(tmp, "路径 中文 привет")
    os.makedirs(uni_dir, exist_ok=True)
    rc, out, err = run([S("dep_guard.py"), "--root", uni_dir, "--offline"])
    rec("D", "非 ASCII 项目路径可用", "Traceback" not in (out + err), "rc=%s" % rc)


# ---------------------------------------------------------------------------
# E · 文档 / 版本一致性
# ---------------------------------------------------------------------------
def group_e():
    try:
        version_file = open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().strip()
    except Exception as ex:
        rec("E", "VERSION 文件可读", False, str(ex))
        return
    rec("E", "VERSION 文件可读", True)

    try:
        skill_md = open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8").read()
    except Exception as ex:
        rec("E", "SKILL.md 可读", False, str(ex))
        return

    def front_ver(text):
        m = re.search(r"^version:\s*(\S+)\s*$", text, re.M)
        return m.group(1) if m else None

    rec("E", "SKILL.md version == VERSION 文件", front_ver(skill_md) == version_file,
        "%s vs %s" % (front_ver(skill_md), version_file))

    en_path = os.path.join(ROOT, "i18n", "en", "SKILL.md")
    if os.path.exists(en_path):
        en_md = open(en_path, encoding="utf-8").read()
        rec("E", "i18n/en/SKILL.md version == VERSION 文件",
            front_ver(en_md) == version_file,
            "%s vs %s" % (front_ver(en_md), version_file))

    # md 里引用的 references/ scripts/ assets/ examples/ 文件是否真实存在
    missing = []
    for md in glob.glob(os.path.join(ROOT, "**", "*.md"), recursive=True):
        if "_deprecated-v1" in md:
            continue
        try:
            text = open(md, encoding="utf-8").read()
        except Exception:
            continue
        for ref in re.findall(
                r"((?:references|scripts|assets|examples)/"
                r"[A-Za-z0-9_\-./]+\.(?:md|py|json|yml))", text):
            if not os.path.exists(os.path.join(ROOT, ref.replace("/", os.sep))):
                missing.append("%s -> %s" % (os.path.relpath(md, ROOT), ref))
    rec("E", "文档引用的文件全部存在", not missing, "; ".join(missing[:6]))

    # 铁律条数：只数「铁律」小节内部的编号项。
    # 早期版本用全文正则 `^\d+\.\s+\*\*`，会把其它小节的编号加粗行也算进来（数出 14 条）。
    sec = section(skill_md, r"^##\s+铁律[（(]")
    if not sec:
        rec("E", "SKILL.md 存在铁律小节", False, "未找到 `## 铁律（` 标题")
    else:
        rec("E", "SKILL.md 存在铁律小节", True)
        n_rules = len(re.findall(r"^\s*\d+\.\s+\*\*", sec, re.M))
        # 标题形如「## 铁律（九条，不可协商）」—— 只取前头的中文数字，
        # 后面的修饰语（"，不可协商"）不参与解析。
        m = re.search(r"^##\s+铁律[（(]([^）)]+)[）)]", skill_md, re.M)
        declared = m.group(1) if m else ""
        mn = re.match(r"^([一二三四五六七八九十]+)\s*条", declared)
        want = CN_NUM.get(mn.group(1)) if mn else None
        rec("E", "SKILL.md 铁律条数与标题声明一致",
            want is not None and n_rules == want,
            "标题声明 %s，小节内实际 %d 条" % (declared or "无", n_rules))


# ---------------------------------------------------------------------------
# F · 资产合法性
# ---------------------------------------------------------------------------
def group_f():
    bad_json = []
    for jf in glob.glob(os.path.join(ROOT, "**", "*.json"), recursive=True):
        try:
            json.load(open(jf, encoding="utf-8"))
        except Exception as ex:
            bad_json.append("%s: %s" % (os.path.relpath(jf, ROOT), ex))
    rec("F", "所有 JSON 资产可解析", not bad_json, "; ".join(bad_json[:4]))

    yml_path = os.path.join(ROOT, "assets", "ci", "github-actions.yml")
    try:
        yml = open(yml_path, encoding="utf-8").read()
        rec("F", "CI yml 非空且含 selfcheck 步骤",
            "selftest.py" in yml and len(yml) > 200)
    except Exception as ex:
        rec("F", "CI yml 非空且含 selfcheck 步骤", False, str(ex))


# ---------------------------------------------------------------------------
# G · 安装目录与工作区同步（可跳过）
# ---------------------------------------------------------------------------
def group_g(installed):
    if not installed or not os.path.isdir(installed):
        sys.stdout.write("SKIP [G] 安装目录检查（未设置或不存在的路径）\n")
        return
    diff = []
    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs
                   if d not in (".git", "__pycache__", ".touchstone")]
        rel = os.path.relpath(dirpath, ROOT)
        troo = installed if rel == "." else os.path.join(installed, rel)
        for f in files:
            # 临时文件 / 编辑器产物不参与同步比对
            if f.startswith(".") or f.endswith((".pyc", ".tmp", ".bak")):
                continue
            s, t = os.path.join(dirpath, f), os.path.join(troo, f)
            if not os.path.exists(t) or not filecmp.cmp(s, t, shallow=False):
                diff.append(os.path.join(rel, f))
    rec("G", "安装目录与工作区逐字节一致", not diff, _brief(diff))

    rc, out, err = run([os.path.join(installed, "scripts", "selftest.py")])
    rec("G", "从安装目录跑 selftest 通过", rc == 0, "rc=%s" % rc)


# ---------------------------------------------------------------------------
# H · 测试条数一致性
#
# 「文档里写的条数」是最容易悄悄烂掉的东西：加了用例忘了改文档，
# 读者照着文档去数就对不上。这一组把条数声明登记成表，运行时跑一遍
# 另两套测试取**实测值**，再逐条比对。
#
# 只登记**格式明确**的声明位置（与上面「铁律条数」的检查同理：靠格式锚定，
# 不做全文猜数字 —— 全文猜会把 "600 条" 之类无关数字一起卷进来）。
# 文档换了新写法要在这里补一条；反过来，**登记了却匹配不到任何文本会判失败**，
# 这样规则不会悄悄失效（比漏登记的危害小得多）。
# ---------------------------------------------------------------------------

# group_g() 里 rec 的条数；改了那边要同步改这里
G_ITEMS = 2

# 这些文件只校验**当前**版本条目，历史条目按当时的事实保留，不参与比对。
HEAD_ONLY = {"CHANGELOG.md"}

# (相对路径, 正则, 捕获组依次对应的键)
# 键取值：selftest / robustness / stability（本地口径）/ stability_ci（--no-install-check 口径）
COUNT_RULES = [
    # README：命令注释 + 测试分工表 + 目录树
    ("README.md", r"快速自检（(\d+) 条", ("selftest",)),
    ("README.md", r"深度健壮性测试（(\d+) 条", ("robustness",)),
    ("README.md", r"工程一致性 / 稳定性测试（(\d+) 条", ("stability",)),
    ("README.md", r"工程一致性测试（(\d+) 条", ("stability",)),
    ("README.md", r"\|\s*用例\s*\|\s*(\d+) 条\s*\|\s*(\d+) 条\s*\|\s*(\d+) 条"
                   r"（`--no-install-check` 时 (\d+) 条）",
     ("selftest", "robustness", "stability", "stability_ci")),
    ("README.md", r"自动降级为 (\d+) 条", ("stability_ci",)),
    ("README.md", r"\*\*(\d+) 条是本地完整模式的数字，(\d+) 条不是",
     ("stability", "stability_ci")),
    # CONTRIBUTING：开发流程里的命令注释 + 下面那段 G 组说明
    ("CONTRIBUTING.md", r"selftest\.py\s+#\s*快速冒烟（(\d+) 条", ("selftest",)),
    ("CONTRIBUTING.md", r"robustness_test\.py\s+#\s*深度健壮性（(\d+) 条", ("robustness",)),
    ("CONTRIBUTING.md", r"stability_test\.py\s+#\s*工程一致性（(\d+) 条", ("stability",)),
    ("CONTRIBUTING.md", r"此时是 \*\*(\d+) 条\*\*", ("stability_ci",)),
    ("CONTRIBUTING.md", r"\*\*不是 (\d+) 条少了两条测试", ("stability",)),
    ("CONTRIBUTING.md", r"CI 跑的就是 (\d+) 条", ("stability_ci",)),
    # references/15：分工表 + 代码块
    ("references/15-stability-performance.md",
     r"\|\s*用例\s*\|\s*(\d+) 条\s*\|\s*(\d+) 条\s*\|\s*(\d+) 条\s*\|",
     ("selftest", "robustness", "stability")),
    ("references/15-stability-performance.md",
     r"selftest\.py\s+#\s*秒级冒烟（(\d+) 条", ("selftest",)),
    ("references/15-stability-performance.md",
     r"robustness_test\.py\s+#\s*深度：(\d+) 条", ("robustness",)),
    ("references/15-stability-performance.md",
     r"stability_test\.py\s+#\s*工程一致性：(\d+) 条", ("stability",)),
    # SKILL.md：自检命令块
    ("SKILL.md", r"selftest\.py\s+#\s*(\d+) 条快速冒烟", ("selftest",)),
    ("SKILL.md", r"robustness_test\.py\s+#\s*(\d+) 条深度", ("robustness",)),
    ("SKILL.md", r"stability_test\.py\s+#\s*(\d+) 条工程一致性", ("stability",)),
    # 仓库自带 CI 与可直接复制的 CI 片段
    (".github/workflows/ci.yml", r"快速冒烟（(\d+) 条", ("selftest",)),
    (".github/workflows/ci.yml", r"深度健壮性（(\d+) 条", ("robustness",)),
    (".github/workflows/ci.yml", r"工程一致性（本地 (\d+) 条；CI 里 (\d+) 条）",
     ("stability", "stability_ci")),
    (".github/workflows/ci.yml", r"整体跳过 → (\d+) 条", ("stability_ci",)),
    ("assets/ci/github-actions.yml", r"快速冒烟（(\d+) 条", ("selftest",)),
    ("assets/ci/github-actions.yml", r"深度健壮性（(\d+) 条", ("robustness",)),
    # 这个片段是给 CI 用的（带 --no-install-check），所以登记成 CI 口径
    ("assets/ci/github-actions.yml", r"工程一致性（(\d+) 条", ("stability_ci",)),
    # README：快速开始末尾的「应输出 N/N 通过」
    ("README.md", r"应输出 (\d+)/(\d+) 通过", ("selftest", "selftest")),
    # 英文文档是平行副本（RELEASE.md 要求与中文版对齐），漏改一处这里会点出来
    ("README.en.md", r"selftest\.py[^\n]*?(\d+) smoke cases", ("selftest",)),
    # 这条以前没登记，于是"70 deep cases"连续两轮漏改 ——
    # 没登记 = 没检查，登记表本身就是覆盖面的上限
    ("README.en.md", r"robustness_test\.py[^\n]*?(\d+) deep cases",
     ("robustness",)),
    ("README.en.md",
     r"stability_test\.py[^\n]*?(\d+) engineering-consistency cases \((\d+) with",
     ("stability", "stability_ci")),
    ("README.en.md", r"stability_test\.py[^\n]*?(\d+) engineering-consistency cases",
     ("stability",)),
    ("README.en.md", r"expects (\d+)/(\d+)", ("selftest", "selftest")),
    ("README.en.md",
     r"\|\s*Cases\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+) \((\d+) with",
     ("selftest", "robustness", "stability", "stability_ci")),
    ("README.en.md", r"degrades to (\d+) cases", ("stability_ci",)),
    ("README.en.md", r"\*\*(\d+) is the full local number; (\d+) does not mean",
     ("stability", "stability_ci")),
    ("README.en.md", r"\*\*(\d+)/(\d+), (\d+)/(\d+), and (\d+)/(\d+) passing\*\*",
     ("selftest", "selftest", "robustness", "robustness", "stability", "stability")),
    ("i18n/en/SKILL.md", r"selftest\.py[^\n]*?(\d+) smoke cases", ("selftest",)),
    ("i18n/en/SKILL.md", r"robustness_test\.py[^\n]*?(\d+) deep cases",
     ("robustness",)),
    ("i18n/en/SKILL.md", r"stability_test\.py[^\n]*?(\d+) engineering-consistency",
     ("stability",)),
    # RELEASE.md 发版前检查清单（形如 38/38）
    ("RELEASE.md", r"selftest\.py\s+#\s*(\d+)/(\d+)", ("selftest", "selftest")),
    ("RELEASE.md", r"robustness_test\.py\s+#\s*(\d+)/(\d+)", ("robustness", "robustness")),
    ("RELEASE.md", r"stability_test\.py\s+#\s*(\d+)/(\d+)", ("stability", "stability")),
    # CHANGELOG 只校验顶部当前条目（历史条目按当时事实保留）
    ("CHANGELOG.md", r"`selftest\.py`[^\n]{0,60}?(\d+)/(\d+)", ("selftest", "selftest")),
    ("CHANGELOG.md", r"`robustness_test\.py`[^\n]{0,60}?(\d+)/(\d+)",
     ("robustness", "robustness")),
    ("CHANGELOG.md", r"`stability_test\.py`[^\n]{0,60}?(\d+)/(\d+)",
     ("stability", "stability")),
]


def _json_total(script):
    """跑一次 <script> --json 取 total（实测条数）；取不到返回 None。

    不假设退出码：用例失败时脚本仍会输出 JSON，条数照样可用。
    有失败用例时 stdout 里会先出现若干行 `FAIL [...]`（rec 直接写 stdout），
    所以从第一个行首 `{` 开始截，而不是傻读整段。
    """
    rc, out, err = run([os.path.join(HERE, script), "--json"], timeout=900)
    if rc == "TIMEOUT":
        return None
    m = re.search(r"^\{", out, re.M)
    if m:
        out = out[m.start():]
    try:
        return int(json.loads(out).get("total"))
    except Exception:
        return None


def _brief(items, cap=8):
    """把明细列表压成一行。

    **截断必须显式标注还剩几条** —— 静默丢掉后面的明细，会让排障的人
    以为问题只有那么多（本轮就是这么漏掉 CHANGELOG 那几条的：前 8 条
    正好被 README/CONTRIBUTING 占满）。
    """
    if len(items) <= cap:
        return "; ".join(items)
    return "%s; …另有 %d 条未显示" % ("; ".join(items[:cap]), len(items) - cap)


def group_h():
    # 本组只 rec 一条，所以「含本组的总条数」= 已有条数 + 1
    self_total = len(results) + 1
    g_count = sum(1 for g, _n, _ok, _d in results if g == "G")
    if g_count == G_ITEMS:
        local_total, ci_total = self_total, self_total - G_ITEMS
    elif g_count == 0:
        # G 组被 --no-install-check 或缺少安装目录整体跳过了
        local_total, ci_total = self_total + G_ITEMS, self_total
    else:
        rec("H", "文档里的测试条数与实测一致", False,
            "G 组条数异常（%d），无法推算 CI 口径" % g_count)
        return

    want = {
        "selftest": _json_total("selftest.py"),
        "robustness": _json_total("robustness_test.py"),
        "stability": local_total,
        "stability_ci": ci_total,
    }

    bad = []
    for key in ("selftest", "robustness"):
        if want[key] is None:
            bad.append("%s --json 没取到 total（实测值缺失）" % key)

    for rel, pat, keys in COUNT_RULES:
        try:
            text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        except Exception as ex:
            bad.append("%s 读不到：%s" % (rel, ex))
            continue
        if rel in HEAD_ONLY:
            # 只留第一个版本条目（第一个 `## ` 到第二个 `## ` 之间）
            parts = re.split(r"^##\s", text, flags=re.M)
            text = parts[1] if len(parts) > 1 else ""
        hits = list(re.finditer(pat, text))
        if not hits:
            bad.append("%s 规则失配（%s）——文档写法变了？" % (rel, pat))
            continue
        for m in hits:
            for i, key in enumerate(keys, start=1):
                if want[key] is None:
                    continue
                got = int(m.group(i))
                if got != want[key]:
                    bad.append("%s：%s 文档写 %d，实测 %d" % (rel, key, got, want[key]))

    rec("H", "文档里的测试条数与实测一致", not bad, _brief(bad))


def main(argv=None):
    global tmp
    _force_utf8()
    argv = list(sys.argv[1:] if argv is None else argv)
    if [a for a in argv if a in ("-h", "--help")]:
        sys.stdout.write(__doc__ or "stability_test.py")
        return 0
    if [a for a in argv if a not in ("--json", "--no-install-check")]:
        sys.stderr.write("[touchstone] 参数错误：%s\n" % argv)
        return 3
    as_json = "--json" in argv
    no_install = "--no-install-check" in argv

    installed = (os.environ.get("TOUCHSTONE_INSTALLED")
                 or os.environ.get("DEHALLU_INSTALLED")  # v4 改名前的旧名，兼容
                 or os.path.join(os.path.expanduser("~"), ".workbuddy", "skills", "touchstone"))

    tmp = tempfile.mkdtemp(prefix="touchstone-stability-")
    good_claims = os.path.join(ROOT, "examples", "claims-good.json")
    if not os.path.exists(good_claims):
        sys.stderr.write("[touchstone] 缺少样例文件：%s\n" % good_claims)
        shutil.rmtree(tmp, ignore_errors=True)
        return 3

    try:
        group_a()
        group_b(good_claims)
        group_c(good_claims)
        group_d(good_claims)
        group_e()
        group_f()
        if not no_install:
            group_g(installed)
        else:
            sys.stdout.write("SKIP [G] 安装目录检查（--no-install-check）\n")
        group_h()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    groups = {}
    for g, n, ok, d in results:
        groups.setdefault(g, [0, 0])
        groups[g][0] += 1
        groups[g][1] += 1 if ok else 0

    tot = sum(v[0] for v in groups.values())
    pas = sum(v[1] for v in groups.values())
    failed = [{"group": g, "name": n, "detail": d}
              for g, n, ok, d in results if not ok]

    if as_json:
        sys.stdout.write(json.dumps({
            "tool": "stability_test.py",
            "root": ROOT,
            "total": tot,
            "passed": pas,
            "failed": len(failed),
            "failures": failed,
            "groups": {g: {"total": v[0], "passed": v[1]}
                       for g, v in sorted(groups.items())},
        }, ensure_ascii=False, indent=2) + "\n")
    else:
        for g in sorted(groups):
            sys.stdout.write("%s：%d/%d\n" % (g, groups[g][1], groups[g][0]))
        sys.stdout.write("\n合计 %d：通过 %d，失败 %d\n" % (tot, pas, tot - pas))
        sys.stdout.write("判定：%s\n" % ("全部通过" if pas == tot else "存在失败"))
    return 0 if pas == tot else 1


if __name__ == "__main__":
    sys.exit(main())
