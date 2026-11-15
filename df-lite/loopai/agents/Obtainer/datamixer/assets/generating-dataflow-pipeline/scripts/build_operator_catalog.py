#!/usr/bin/env python3
"""Build function/domain/operator references from DataFlow source without imports."""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import re
import sys
import warnings
from collections import defaultdict
from pathlib import Path


FUNCTIONS = {
    "generate": ("生成与构造", "生成文本、问题、答案、向量，或转换文档与构造数据。"),
    "filter": ("过滤与选样", "按规则、质量、正确性、重复度或覆盖度保留与淘汰样本。"),
    "eval": ("评估与分类", "计算分数、验证结果或类别；读取输出行为确认是否另需过滤。"),
    "refine": ("清洗与改写", "清洗、规范化或改写已有字段与 DataFrame。"),
}
DOMAINS = {
    "core_text": "通用文本与 QA / 检索",
    "general_text": "通用文本质量与清洗",
    "reasoning": "数学与通用推理",
    "code": "代码",
    "text2sql": "Text2SQL 与数据库",
    "agentic_rag": "文档证据与多跳 RAG",
    "conversations": "对话与函数调用",
    "chemistry": "化学文本与 SMILES",
    "knowledge_cleaning": "文档解析与知识清洗",
    "text_pt": "预训练文本",
    "text_sft": "指令微调数据",
    "core_speech": "语音",
    "core_vision": "视觉",
    "pdf2vqa": "PDF 与视觉问答",
}
EXAMPLES = {
    "core_text": ["basic_generate_and_filter.md", "multifield_scoring.md", "multi_stage_pipeline.md", "text2qa_pipeline.md", "text_benchmark_eval_pipelines.md"],
    "general_text": ["text_synthesis_and_quality_pipelines.md"],
    "reasoning": ["reasoning_math_pipeline.md", "reasoning_general_pipeline.md", "reasoning_math_fusion_pipeline.md", "reasoning_pretrain_pipeline.md", "reasoning_diy_pipeline.md", "reasoning_cpu_clean_pipeline.md"],
    "code": ["code_text_pipelines.md"],
    "text2sql": ["text2sql_text_pipelines.md"],
    "agentic_rag": ["agentic_rag_text_pipeline.md"],
    "conversations": ["function_call_text_pipeline.md", "text_synthesis_and_quality_pipelines.md"],
    "chemistry": ["chemistry_smiles_text_pipeline.md"],
    "knowledge_cleaning": ["kbc_pdf_to_qa.md"],
    "text_pt": ["text_synthesis_and_quality_pipelines.md"],
    "text_sft": ["text_synthesis_and_quality_pipelines.md"],
}
NOTES = {
    "PromptedGenerator": "最终训练答案使用空 system_prompt、空 user_prompt、json_schema=None，只传规范任务。源码跳过假值输入但整列赋值，混入空值可能造成长度不匹配，先过滤空输入。",
    "FormatStrPromptedGenerator": "prompt_template 必须实例化 FormatStrPrompt；run 的关键字名对应模板占位符，值对应已有列名。生成最终训练答案时模板只能呈现规范任务，不注入 gold/reference 答案；训练格式按用户目标设置。",
    "Text2MultiHopQAGenerator": "QA_pairs 是嵌套 dict 列表，question/answer 不是独立列。逐 QA 评估前先展开；num_q 是保留上限。输入清洗阈值与嵌套输出见源码。",
    "GeneralFilter": "每个规则接收整个 DataFrame 并返回同长度 bool Series，所有规则按 AND 组合；不是逐行 lambda，也不会生成评分列。",
    "PandasOperator": "自定义转换可能改变行数或列；按实际输出计数并明确分支合并顺序，无固定 ID 或 lineage 列要求。",
    "PromptedFilter": "仅接收一个 input_key；多字段先组合 payload。评估最终答案时 payload 包含问题、候选答案及可用验证依据；阈值决定哪些行保留。",
    "PromptedEvaluator": "评分不等于过滤；需要筛选时在评分后连接 GeneralFilter，解析失败不得当作合格分。",
    "KCenterGreedyFilter": "先生成 embedding，再按多样性选样；检查 embedding 列与向量维数。",
    "RetrievalGenerator": "run 是异步方法，必须 await；检索服务初始化、索引与文档标识应在 trial 中验证。",
    "ReasoningAnswerGenerator": "检查默认 prompt_template 是否注入推理或格式要求；无法仅传规范任务时不能用它生成最终训练 target。",
    "BenchDatasetEvaluator": "语义正确性评估必须包含问题上下文；该算子不支持时改用 BenchDatasetEvaluatorQuestion。",
    "BenchDatasetEvaluatorQuestion": "同时传规范问题、候选答案和可信 gold；保留原始评审输出及解析结果。",
    "CodeSandboxSampleEvaluator": "在配置的代码沙箱内执行，记录测试结果、超时与错误；LLM 质量分不能替代执行正确性。",
    "SQLGenerator": "依赖配置完成的 DatabaseManager 与真实数据库；按数据库生成新行，在报告中记录所用数据库。执行验证后再生成问题，gold 与 badcase 原文不得进入最终答案生成请求。",
    "SQLExecutabilityFilter": "在生成所用的同一数据库上验证 SQL；另行检查只读性，执行成功本身不证明题目与 SQL 语义对应。",
    "SQLExecutionFilter": "核对实现与参数，不要与 SQLExecutabilityFilter 混用；在同一数据库上执行并保留诊断。",
    "Text2SQLCorrespondenceFilter": "检查问题、证据与 SQL 对应性；上游 SQL 的执行验证和只读检查仍需独立保留。",
    "SmilesEquivalenceDatasetEvaluator": "字符串相同与分子等价不同，使用分子等价性结果判定。",
}


def literal_text(node: ast.AST | None) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return literal_text(node.left) + literal_text(node.right)
    return ""


def description(cls: ast.ClassDef) -> str:
    """Read literal get_desc branches; never execute third-party source."""
    fn = next((n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "get_desc"), None)
    if fn:
        for n in ast.walk(fn):
            if isinstance(n, ast.If) and isinstance(n.test, ast.Compare):
                test = n.test
                if isinstance(test.left, ast.Name) and test.left.id == "lang" and any(isinstance(v, ast.Constant) and v.value == "zh" for v in test.comparators):
                    for ret in n.body:
                        if isinstance(ret, ast.Return) and (value := literal_text(ret.value)):
                            return value.strip()
        for n in ast.walk(fn):
            if isinstance(n, ast.Return) and (value := literal_text(n.value)):
                return value.strip()
    return (ast.get_docstring(cls) or "").strip()


def method(cls: ast.ClassDef, name: str, classes: dict, seen: frozenset = frozenset()):
    for n in cls.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name:
            return n, cls.name
    for base in cls.bases:
        if isinstance(base, ast.Name) and base.id in classes and base.id not in seen:
            found = method(classes[base.id], name, classes, seen | {cls.name})
            if found:
                return found
    return None


def signature(fn: ast.AST, display_name: str) -> str:
    args = copy.deepcopy(fn.args)
    if args.posonlyargs and args.posonlyargs[0].arg == "self":
        args.posonlyargs.pop(0)
    elif args.args and args.args[0].arg == "self":
        args.args.pop(0)
    prefix = "async " if isinstance(fn, ast.AsyncFunctionDef) else ""
    result = f"{prefix}{display_name}({ast.unparse(args)})"
    if getattr(fn, "returns", None):
        result += " -> " + ast.unparse(fn.returns)
    return result


def parameters(fn):
    positional = fn.args.posonlyargs + fn.args.args
    defaults = [None] * (len(positional) - len(fn.args.defaults)) + list(fn.args.defaults)
    yield from ((a.arg, default) for a, default in zip(positional, defaults) if a.arg != "self")
    yield from ((a.arg, default) for a, default in zip(fn.args.kwonlyargs, fn.args.kw_defaults))


def markdown_cell(value: str) -> str:
    return re.sub(r"\s+", " ", value).replace("|", "&#124;")


def read_operators(source: Path) -> list[dict]:
    result = []
    for path in sorted((source / "operators").rglob("*.py")):
        source_bytes = path.read_bytes()
        code = source_bytes.decode("utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(code, filename=str(path))
        classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
        for cls in classes.values():
            registered = any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and isinstance(d.func.value, ast.Name) and d.func.value.id == "OPERATOR_REGISTRY" and d.func.attr == "register" for d in cls.decorator_list)
            if not registered:
                continue
            domain, function = path.relative_to(source / "operators").parts[:2]
            if function not in FUNCTIONS or domain not in DOMAINS:
                raise ValueError(f"Unclassified operator: {path}:{cls.name}")
            run = method(cls, "run", classes)
            init = method(cls, "__init__", classes)
            if run is None:
                raise ValueError(f"Cannot resolve run() for {cls.name}")
            desc = description(cls)
            summary = next((s.strip() for s in desc.splitlines() if s.strip()), cls.name)
            relative = "dataflow/" + path.relative_to(source).as_posix()
            module = relative[:-3].replace("/", ".")
            result.append({
                "name": cls.name, "domain": domain, "function": function,
                "path": f"{function}/{domain}/{cls.name}.md",
                "source": relative, "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
                "module": module, "line": cls.lineno, "description": desc,
                "summary": summary[:180], "class": cls, "tree": tree,
                "run": run, "init": init,
            })
    if not result or len({r["name"] for r in result}) != len(result):
        raise ValueError("Catalog is empty or has duplicate operator names")
    return result


def render_leaf(op: dict) -> str:
    name, cls = op["name"], op["class"]
    fn, owner = op["run"]
    lines = [f"# {name}", "", f"[返回领域目录](index.md) · {FUNCTIONS[op['function']][0]} / {DOMAINS[op['domain']]}", "", op["description"] or f"原生 {op['domain']} {op['function']} 算子；行为以实现为准。", "", "## 导入与源码", "", "```python", f"from {op['module']} import {name}", "```", "", f"源码：`{op['source']}:{op['line']}`；SHA-256：`{op['source_sha256']}`。", "源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。", "", "## 调用签名", "", "```python"]
    if op["init"]:
        lines.append(signature(op["init"][0], name))
    else:
        lines.append(f"{name}()  # 类中未定义构造函数；检查外部基类")
    lines += [signature(fn, "run"), "```", ""]
    if owner != name:
        lines += [f"`run()` 继承自同模块的 `{owner}`。", ""]
    if op["init"] and op["init"][1] != name:
        lines += [f"构造函数继承自 `{op['init'][1]}`。", ""]
    fields = [(key, default) for key, default in parameters(fn) if "key" in key]
    if fields:
        lines += ["## 字段参数", "", "字段名参数及其默认值如下；默认字符串是列名，不是样本内容。", "", "| 参数 | 默认值 |", "| --- | --- |"]
        lines += [f"| `{key}` | `{markdown_cell(ast.unparse(default))}` |" if default is not None else f"| `{key}` | 必填 |" for key, default in fields]
        lines.append("")
    if fn.args.kwarg:
        lines += [f"`**{fn.args.kwarg.arg}` 是动态参数；按源码中的映射/模板约定传入，不能从静态签名推断列名。", ""]
    # Function-local return expressions, excluding returns of nested helpers.
    returns = []
    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return
        if isinstance(node, ast.Return):
            expr = ast.unparse(node.value) if node.value is not None else "None"
            if expr not in returns:
                returns.append(expr)
        for child in ast.iter_child_nodes(node):
            visit(child)
    for statement in fn.body:
        visit(statement)
    lines += ["## 执行与返回", ""]
    if doc := ast.get_docstring(fn):
        lines += [doc, ""]
    if isinstance(fn, ast.AsyncFunctionDef):
        lines += ["异步执行：使用 `await operator.run(...)`。", ""]
    lines += ["`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：", ""]
    lines += [f"- `{markdown_cell(expr)}`" for expr in returns] if returns else ["- 未显式返回值。"]
    decorators = [ast.unparse(d) for d in cls.decorator_list if "OPERATOR_REGISTRY" not in ast.unparse(d)]
    if decorators:
        lines += ["", "## Prompt / 装饰器约束", "", "```python", *decorators, "```"]
    dependencies = set()
    for n in ast.walk(op["tree"]):
        modules = [n.module] if isinstance(n, ast.ImportFrom) and n.module else [x.name for x in n.names] if isinstance(n, ast.Import) else []
        dependencies.update(m.split(".")[0] for m in modules if m.split(".")[0] not in sys.stdlib_module_names and m.split(".")[0] != "dataflow")
    if dependencies:
        lines += ["", "## 依赖模块", "", "源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：", "", ", ".join(f"`{d}`" for d in sorted(dependencies)) + "。"]
    if name in NOTES:
        lines += ["", "## 使用注意", "", NOTES[name]]
    return "\n".join(lines) + "\n"


def build(source: Path, skill: Path) -> dict[str, str]:
    ops = read_operators(source)
    grouped = defaultdict(lambda: defaultdict(list))
    output = {}
    for op in ops:
        grouped[op["function"]][op["domain"]].append(op)
        output[op["path"]] = render_leaf(op)
    for function, domains in grouped.items():
        title, detail = FUNCTIONS[function]
        lines = [f"# {title}：领域导航", "", "[返回技能入口](../../../SKILL.md)", "", detail, "", "第二级：只打开本次任务相关的领域，再从该领域选择算子；本页不展开 API。", "", "| 领域 | 适用范围 | 算子数 |", "| --- | --- | ---: |"]
        for domain, items in sorted(domains.items()):
            lines.append(f"| [{domain}]({domain}/index.md) | {DOMAINS[domain]} | {len(items)} |")
            rows = [f"# {title} / {DOMAINS[domain]}", "", "[返回功能目录](../index.md)", "", "第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。", "", "| 原生算子 | 源码说明摘要 |", "| --- | --- |"]
            for item in sorted(items, key=lambda x: x["name"]):
                rows.append(f"| [{item['name']}]({item['name']}.md) | {markdown_cell(item['summary'])} |")
            examples = [e for e in EXAMPLES.get(domain, []) if (skill / "examples" / e).exists()]
            if examples:
                rows += ["", "## 相关流水线", "", "按目标选择示例；实例中的参数和提示词服从当前任务约束。", ""]
                rows += [f"- [{e}](../../../../examples/{e})" for e in examples]
            if domain == "text2sql":
                rows += ["", "Text2SQL 数据库准备、badcase 能力种子提取属于输入准备。原生生成与验证链参见上述示例；调用 DatabaseManager 时使用同一真实数据库，保留只读执行证据与数据库来源。"]
            output[f"{function}/{domain}/index.md"] = "\n".join(rows) + "\n"
        output[f"{function}/index.md"] = "\n".join(lines) + "\n"
    manifest = {
        "schema_version": 1,
        "source": "DataFlow source snapshot; verify imports/dependencies in the execution environment",
        "operator_count": len(ops),
        "functions": {f: {d: len(items) for d, items in sorted(domains.items())} for f, domains in sorted(grouped.items())},
        "operators": [{k: op[k] for k in ("name", "domain", "function", "path", "source", "source_sha256", "module", "line")} for op in sorted(ops, key=lambda x: x["path"])],
    }
    output["catalog.json"] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Directory containing DataFlow's operators/ (the dataflow package directory)")
    parser.add_argument("--skill", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--check", action="store_true", help="Verify generated files without writing")
    args = parser.parse_args()
    output = build(args.source, args.skill)
    root = args.skill / "references" / "operators"
    old_manifest = root / "catalog.json"
    # Remove only files tracked by the previous generator manifest.
    previous = json.loads(old_manifest.read_text()) if old_manifest.exists() else {}
    previous_files = {r["path"] for r in previous.get("operators", [])}
    for function, domains in previous.get("functions", {}).items():
        previous_files.add(f"{function}/index.md")
        previous_files.update(f"{function}/{domain}/index.md" for domain in domains)
    stale = previous_files - output.keys()
    issues = []
    for relative, content in output.items():
        path = root / relative
        if args.check:
            if not path.exists() or path.read_text() != content:
                issues.append(relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    for relative in stale:
        path = root / relative
        if args.check:
            if path.exists():
                issues.append(relative)
        elif path.exists():
            path.unlink()
    if issues:
        raise SystemExit("Catalog differs from source: " + ", ".join(sorted(issues)))
    print(json.dumps({"operators": json.loads(output["catalog.json"])["operator_count"], "files": len(output), "checked": args.check}))


if __name__ == "__main__":
    main()
