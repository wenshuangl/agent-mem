"""按当前可见版本重新识别因果线索，不重复写入图谱。"""

from agent_mem.core.engine_v2 import MemoryEngine

graph = MemoryEngine().graph()
print(f"扫描 {len(graph['nodes'])} 条，识别 {len(graph['chains'])} 条线索")
