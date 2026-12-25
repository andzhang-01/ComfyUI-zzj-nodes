# -*- coding: utf-8 -*-
import ast
import math

from ._zzj_common import ANY as any


# ───────────────────────────────────────────────────────────────────────────
# 表达式安全求值：用 AST 白名单替代 eval()
# 原实现 eval(值, {"__builtins__": {}}, safe_dict) 的沙盒可被
# `().__class__.__bases__[0].__subclasses__()` 一类路径绕过；
# 这里只放行数字常量、变量名、白名单函数调用与白名单运算符。
# ───────────────────────────────────────────────────────────────────────────
_SAFE_FUNCS = {
    "abs": abs, "round": round, "min": min, "max": max,
    "pow": pow, "int": int, "float": float, "sum": sum,
    "sqrt": math.sqrt, "log": math.log, "log10": math.log10,
    "log2": getattr(math, "log2", None), "sin": math.sin, "cos": math.cos,
    "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "atan2": math.atan2, "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "exp": math.exp, "fabs": math.fabs, "fmod": math.fmod, "fsum": math.fsum,
    "copysign": math.copysign, "hypot": math.hypot, "degrees": math.degrees,
    "radians": math.radians, "isnan": math.isnan, "isinf": math.isinf,
    "isfinite": math.isfinite, "factorial": math.factorial, "gcd": math.gcd,
    "ceil": math.ceil, "floor": math.floor, "trunc": math.trunc,
    "prod": math.prod, "dist": math.dist,
}
_SAFE_FUNCS = {k: v for k, v in _SAFE_FUNCS.items() if v is not None}

_SAFE_CONSTS = {
    "pi": math.pi, "e": math.e, "tau": math.tau,
}

_BIN_OPS = {
    ast.Add: lambda x, y: x + y,
    ast.Sub: lambda x, y: x - y,
    ast.Mult: lambda x, y: x * y,
    ast.Div: lambda x, y: x / y,
    ast.FloorDiv: lambda x, y: x // y,
    ast.Mod: lambda x, y: x % y,
    ast.Pow: lambda x, y: x ** y,
    ast.BitAnd: lambda x, y: int(x) & int(y),
    ast.BitOr: lambda x, y: int(x) | int(y),
    ast.BitXor: lambda x, y: int(x) ^ int(y),
    ast.LShift: lambda x, y: int(x) << int(y),
    ast.RShift: lambda x, y: int(x) >> int(y),
}
_UNARY_OPS = {
    ast.UAdd: lambda x: +x,
    ast.USub: lambda x: -x,
    ast.Invert: lambda x: ~int(x),
    ast.Not: lambda x: not x,
}


class _ExpressionEvaluator:
    """受限 AST 解释器：只支持数值/布尔运算与白名单函数，绝不允许属性访问或下标。"""

    def __init__(self, variables):
        self.variables = variables

    def eval(self, node):
        if isinstance(node, ast.Expression):
            return self.eval(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float, bool)):
                return node.value
            raise ValueError(f"不支持的常量类型: {type(node.value).__name__}")
        if isinstance(node, ast.Name):
            if node.id in self.variables:
                return self.variables[node.id]
            if node.id in _SAFE_CONSTS:
                return _SAFE_CONSTS[node.id]
            raise ValueError(f"未知变量或常量: {node.id}")
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](self.eval(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left = self.eval(node.left)
            right = self.eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("指数过大")
            return _BIN_OPS[type(node.op)](left, right)
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            values = [bool(self.eval(v)) for v in node.values]
            return all(values) if isinstance(node.op, ast.And) else any(values)
        if isinstance(node, ast.Compare):
            left = self.eval(node.left)
            for op, comparator in zip(node.ops, node.comparators):
                right = self.eval(comparator)
                if isinstance(op, ast.Eq):
                    ok = left == right
                elif isinstance(op, ast.NotEq):
                    ok = left != right
                elif isinstance(op, ast.Gt):
                    ok = left > right
                elif isinstance(op, ast.GtE):
                    ok = left >= right
                elif isinstance(op, ast.Lt):
                    ok = left < right
                elif isinstance(op, ast.LtE):
                    ok = left <= right
                else:
                    raise ValueError(f"不支持的比较运算符: {type(op).__name__}")
                if not ok:
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self.eval(node.body) if self.eval(node.test) else self.eval(node.orelse)
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
                raise ValueError("只允许调用内置数学函数")
            if node.keywords:
                raise ValueError("函数调用不支持关键字参数")
            args = [self.eval(a) for a in node.args]
            return _SAFE_FUNCS[node.func.id](*args)
        if isinstance(node, (ast.List, ast.Tuple)):
            return [self.eval(e) for e in node.elts]
        raise ValueError(f"不支持的表达式语法: {type(node).__name__}")


def safe_eval(expression, variables):
    """安全求值数学表达式；等价于受限的 eval，但不可逃逸。"""
    tree = ast.parse(str(expression), mode="eval")
    return _ExpressionEvaluator(variables).eval(tree)


def to_number(value):
    if value is None:
        return 0.0
    if isinstance(value, str):
        expression = value.strip()
        if not expression:
            return 0.0
        # 兼容比例字符串或全角数学符号，例如 3:4、3：4、3×4。
        expression = (expression
                      .replace(":", "/")
                      .replace("：", "/")
                      .replace("／", "/")
                      .replace("×", "*")
                      .replace("＊", "*")
                      .replace("＋", "+")
                      .replace("－", "-")
                      .replace("−", "-")
                      .replace("（", "(")
                      .replace("）", ")"))
        try:
            tree = ast.parse(expression, mode="eval")
            return float(_eval_numeric_expression(tree.body))
        except (SyntaxError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _eval_numeric_expression(node):
    """仅求值纯数字算术表达式；名称/调用会被拒绝。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval_numeric_expression(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp):
        left = _eval_numeric_expression(node.left)
        right = _eval_numeric_expression(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Mod):
            return left % right
        if isinstance(node.op, ast.Pow):
            return left ** right
    raise ValueError("不是可计算的数字表达式")


HELP_TEXT = """┌─────────────────────────────┐
│         数学运算 zzj — 表达式用法        │
└─────────────────────────────┘

【输入变量】
  a, b, c, d, f  (支持 int / float / 字符串数字)

【算术运算符】
  +   加法        a + b
  -   减法        a - b
  *   乘法        a * b
  /   除法        a / b          → 浮点结果
  //  整除        a // b         → 向下取整
  %   取余        a % b
  **  幂运算      a ** 10        → a 的 10 次方

【比较运算符】
  ==  等于        a == b  → True:1 / False:0
  !=  不等于      a != b
  >   大于        a > b
  <   小于        a < b
  >=  大于等于    a >= b
  <=  小于等于    a <= b

【逻辑运算符】
  and  与         (a>0) and (b>0)
  or   或         (a>0) or (b>0)
  not  非         not(a>0)

【数学函数 — 取整函数】
  ceil(x)    向上取整        ceil(a)
  floor(x)   向下取整        floor(a)
  trunc(x)   截断小数        trunc(a)


【位运算符】
  &   按位与      int(a) & int(b)
  |   按位或      int(a) | int(b)
  ^   按位异或    int(a) ^ int(b)
  ~   按位取反    ~int(a)
  <<  左移        int(a) << int(b)
  >>  右移        int(a) >> int(b)

【内置函数】
  abs(x)          绝对值          abs(a)
  round(x)        四舍五入        round(a)
  round(x, n)     保留n位小数     round(a, 2)
  min(a, b, ...)  最小值          min(a, b, c)
  max(a, b, ...)  最大值          max(a, b, c)
  pow(x, y)       幂运算          pow(a, 10)
  int(x)          转整数          int(a)
  float(x)        转浮点          float(a)
  sum([...])      求和            sum([a, b, c])

【数学函数 — 三角函数】
  sin(x)     正弦            sin(a)
  cos(x)     余弦            cos(a)
  tan(x)     正切            tan(a)
  asin(x)    反正弦          asin(a)
  acos(x)    反余弦          acos(a)
  atan(x)    反正切          atan(a)
  atan2(y,x) 双参反正切      atan2(a, b)
  sinh(x)    双曲正弦        sinh(a)
  cosh(x)    双曲余弦        cosh(a)
  tanh(x)    双曲正切        tanh(a)

【数学函数 — 对数与指数】
  sqrt(x)    平方根          sqrt(a)
  exp(x)     e 的 x 次方     exp(a)
  log(x)     自然对数 ln     log(a)
  log(x, b)  指定底数对数    log(a, 10)
  log2(x)    以2为底对数     log2(a)
  log10(x)   以10为底对数    log10(a)
  pow(x, y)  幂运算(返回float) pow(a, 2)

【数学函数 — 其他函数】
  fabs(x)    绝对值(返回float)  fabs(a)
  fmod(x,y)  浮点取余         fmod(a, b)
  fsum([...]) 精确浮点求和     fsum([a, b])
  copysign(x,y) 用y的符号赋给x  copysign(a, b)
  hypot(x, y) 欧几里得距离     hypot(a, b)
  degrees(x) 弧度转角度        degrees(a)
  radians(x) 角度转弧度        radians(a)
  isnan(x)   是否为NaN        isnan(a)  → 1/0
  isinf(x)   是否为无穷大      isinf(a)  → 1/0
  isfinite(x) 是否为有限数      isfinite(a) → 1/0
  prod([...]) 列表乘积          prod([a, b, c])
  factorial(x) 阶乘            factorial(int(a))
  gcd(x, y)  最大公约数        gcd(int(a), int(b))
  dist([...],[...]) 两点距离   dist([a, b], [c, d])

【数学常量】
  pi         圆周率 3.141592653589793
  e          自然常数 2.718281828459045
  tau        2π = 6.283185307179586

【常用示例】
  a**10                  a 的 10 次方
  sqrt(a**2 + b**2)      勾股定理
  round(a/b * 100, 2)    百分比保留2位
  max(a, b, c)           三者取最大
  min(a, b) * 0.5        最小值的一半
  int(a) | int(b)        位运算或
  (a + b + c) / 3        平均值
  log(a, 2)              以2为底的对数
  radians(a)             角度转弧度
  a if a > b else b      三元表达式"""


class ZzjMathExpression:

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "值1": ("STRING", {"default": "", "placeholder": "例如: a+b*c, round(c/a)"}),
                "值2": ("STRING", {"default": "", "placeholder": "例如: (a+c-d*f)//2"}),
            },
            "optional": {
                "a": (any, {"default": 0, "forceInput": True}),
                "b": (any, {"default": 0, "forceInput": True}),
                "c": (any, {"default": 0, "forceInput": True}),
                "d": (any, {"default": 0, "forceInput": True}),
                "f": (any, {"default": 0, "forceInput": True}),
            },
        }

    RETURN_TYPES = ("INT", "FLOAT", "INT", "FLOAT", "STRING")
    RETURN_NAMES = ("整数1", "浮点1", "整数2", "浮点2", "？帮助")
    FUNCTION = "calculate"
    DESCRIPTION = "用安全表达式计算两个数值（如比例），支持变量 a/b/c/d/f 与常用数学函数。"
    CATEGORY = "zzj/数值"
    OUTPUT_NODE = False

    @staticmethod
    def to_number(value):
        return to_number(value)

    @staticmethod
    def _eval_numeric_expression(node):
        return _eval_numeric_expression(node)

    def calculate(self, 值1, 值2, a=0, b=0, c=0, d=0, f=0):
        if not 值1 and not 值2:
            return (0, 0.0, 0, 0.0, HELP_TEXT)

        a = self.to_number(a)
        b = self.to_number(b)
        c = self.to_number(c)
        d = self.to_number(d)
        f = self.to_number(f)

        variables = {'a': a, 'b': b, 'c': c, 'd': d, 'f': f}

        整数1, 浮点1, 整数2, 浮点2 = 0, 0.0, 0, 0.0

        if 值1:
            try:
                result1 = safe_eval(值1, variables)
                浮点1 = float(result1)
                整数1 = int(round(浮点1))
            except Exception as ex:
                raise ValueError(f"值1计算错误: {str(ex)}")

        if 值2:
            try:
                result2 = safe_eval(值2, variables)
                浮点2 = float(result2)
                整数2 = int(round(浮点2))
            except Exception as ex:
                raise ValueError(f"值2计算错误: {str(ex)}")

        return (整数1, 浮点1, 整数2, 浮点2, HELP_TEXT)

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        值1 = kwargs.get("值1", "")
        值2 = kwargs.get("值2", "")
        a = cls.to_number(kwargs.get("a", 0))
        b = cls.to_number(kwargs.get("b", 0))
        c = cls.to_number(kwargs.get("c", 0))
        d = cls.to_number(kwargs.get("d", 0))
        f = cls.to_number(kwargs.get("f", 0))

        return f"{值1}|{值2}|{a:.10g}|{b:.10g}|{c:.10g}|{d:.10g}|{f:.10g}"
