import csv
import os
from typing import Set
from neo4j_utils import Neo4jDatabase

class Neo4jCSVImporter:
    def __init__(self, uri, user, password, database=None):
        """
        初始化CSV导入器
        """
        self.db = Neo4jDatabase(uri, user, password, database=database)

    def import_nodes(self, csv_file_path):
        """
        从CSV文件导入节点数据
        """
        print(f"开始导入节点数据: {csv_file_path}")
        success_count = 0
        error_count = 0
        
        with open(csv_file_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            
            for row in reader:
                try:
                    # 解析节点数据
                    node_id = row['id:ID']
                    node_label = row['label:LABEL']
                    node_name = row['name']
                    
                    # 创建实体字典
                    entity = {
                        "name": node_id,  # 使用ID作为唯一标识符
                        "type": node_label,
                        "description": node_name
                    }
                    
                    # 调用创建或更新实体的方法
                    if self.db.create_or_update_entity(entity):
                        success_count += 1
                    else:
                        error_count += 1
                    
                    # 每100个节点显示一次进度
                    if (success_count + error_count) % 100 == 0:
                        print(f"已处理 {success_count + error_count} 个节点...")
                        
                except Exception as e:
                    print(f"导入节点出错: {row}, 错误: {str(e)}")
                    error_count += 1
        
        print(f"节点导入完成 - 成功: {success_count}, 失败: {error_count}")

    def import_relationships(self, csv_file_path):
        """
        从CSV文件导入关系数据
        """
        print(f"开始导入关系数据: {csv_file_path}")
        success_count = 0
        error_count = 0
        
        with open(csv_file_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            
            for row in reader:
                try:
                    # 解析关系数据
                    start_id = row[':START_ID']
                    end_id = row[':END_ID']
                    rel_type = row[':TYPE']
                    
                    # 跳过无效数据
                    if start_id == 'ship_nan' or end_id == 'seg_nan' or start_id == '' or end_id == '':
                        continue
                    
                    # 创建关系字典
                    relation = {
                        "source": start_id,
                        "target": end_id,
                        "type": rel_type,
                        "description": f"{rel_type}关系"
                    }
                    
                    # 调用创建或更新关系的方法
                    if self.db.create_or_update_relation(relation):
                        success_count += 1
                    else:
                        error_count += 1
                    
                    # 每100个关系显示一次进度
                    if (success_count + error_count) % 100 == 0:
                        print(f"已处理 {success_count + error_count} 个关系...")
                        
                except Exception as e:
                    print(f"导入关系出错: {row}, 错误: {str(e)}")
                    error_count += 1
        
        print(f"关系导入完成 - 成功: {success_count}, 失败: {error_count}")

    def _entity_key(self, domain: str, value: str) -> str:
        value = (value or '').strip()
        return f"{domain}::{value}" if value else ''

    def import_from_folder(self, base_dir: str):
        """
        根据 excel_csv_output 中的多张CSV导入节点和关系
        - ship_types.csv: ship_type
        - segments.csv: segment
        - processes.csv: process
        - work_types.csv: work_type
        - ship_type_segment_relation.csv: ship_type,segment
        - segment_process_relation.csv: segment,process
        - process_work_type_relation.csv: process,work_type(可能为多值，"、"分隔)
        """
        print(f"扫描目录: {base_dir}")

        created_entities: Set[str] = set()

        def ensure_entity(domain: str, raw_value: str):
            key = self._entity_key(domain, raw_value)
            if not key or key in created_entities:
                return key
            entity = {
                "name": key,
                "type": domain,
                "description": (raw_value or '').strip()
            }
            if self.db.create_or_update_entity(entity):
                created_entities.add(key)
            else:
                print(f"创建实体失败: {entity}")
            return key

        # 1) 先导入四类节点
        node_files = [
            ("ship_types.csv", "ship_type", "ShipType"),
            ("segments.csv", "segment", "Segment"),
            ("processes.csv", "process", "Process"),
            ("work_types.csv", "work_type", "WorkType"),
        ]
        for filename, column, domain in node_files:
            path = os.path.join(base_dir, filename)
            if not os.path.exists(path):
                print(f"跳过(不存在): {path}")
                continue
            print(f"导入节点文件: {path}")
            with open(path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                if column not in reader.fieldnames:
                    print(f"文件{filename}缺少列: {column}")
                    continue
                for row in reader:
                    raw_val = row.get(column, '').strip()
                    if not raw_val:
                        continue
                    ensure_entity(domain, raw_val)

        # 2) 导入关系：ShipType -> Segment
        rel_specs = [
            ("ship_type_segment_relation.csv", ("ship_type", "segment"), ("ShipType", "Segment"), "HAS_SEGMENT"),
            ("segment_process_relation.csv", ("segment", "process"), ("Segment", "Process"), "HAS_PROCESS"),
        ]
        for filename, (src_col, tgt_col), (src_domain, tgt_domain), rel_type in rel_specs:
            path = os.path.join(base_dir, filename)
            if not os.path.exists(path):
                print(f"跳过(不存在): {path}")
                continue
            print(f"导入关系文件: {path}")
            success_count = 0
            error_count = 0
            with open(path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    src_raw = (row.get(src_col, '') or '').strip()
                    tgt_raw = (row.get(tgt_col, '') or '').strip()
                    if not src_raw or not tgt_raw:
                        continue
                    src_key = ensure_entity(src_domain, src_raw)
                    tgt_key = ensure_entity(tgt_domain, tgt_raw)
                    relation = {
                        "source": src_key,
                        "target": tgt_key,
                        "type": rel_type,
                        "description": f"{src_raw} {rel_type} {tgt_raw}"
                    }
                    if self.db.create_or_update_relation(relation):
                        success_count += 1
                    else:
                        error_count += 1
                    if (success_count + error_count) % 100 == 0:
                        print(f"已处理 {success_count + error_count} 条关系...")
            print(f"关系导入完成 - 成功: {success_count}, 失败: {error_count}")

        # 3) 导入关系：Process -> WorkType（可能多值）
        pwt_path = os.path.join(base_dir, "process_work_type_relation.csv")
        if os.path.exists(pwt_path):
            print(f"导入关系文件: {pwt_path}")
            success_count = 0
            error_count = 0
            with open(pwt_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    proc_raw = (row.get('process', '') or '').strip()
                    wt_raw = (row.get('work_type', '') or '').strip()
                    if not proc_raw or not wt_raw:
                        continue
                    proc_key = ensure_entity('Process', proc_raw)
                    # 按中文顿号 '、' 拆分
                    work_types = [w.strip() for w in wt_raw.split('、') if w.strip()]
                    for wt in work_types:
                        wt_key = ensure_entity('WorkType', wt)
                        relation = {
                            "source": proc_key,
                            "target": wt_key,
                            "type": "REQUIRES_WORK_TYPE",
                            "description": f"{proc_raw} 需要工种 {wt}"
                        }
                        if self.db.create_or_update_relation(relation):
                            success_count += 1
                        else:
                            error_count += 1
                        if (success_count + error_count) % 100 == 0:
                            print(f"已处理 {success_count + error_count} 条关系...")
            print(f"关系导入完成 - 成功: {success_count}, 失败: {error_count}")
        else:
            print(f"跳过(不存在): {pwt_path}")

    def close(self):
        """
        关闭数据库连接
        """
        self.db.close()

if __name__ == '__main__':
    # 配置数据库连接信息
    uri = "bolt://localhost:7687"
    user = "neo4j"  # 如有自定义用户名，请修改
    password = "19940806lxp"  # 请根据实际情况修改密码
    database = "cx-fd"  # 目标图数据库名称
    
    # 目录路径
    excel_csv_dir = os.path.join("excel_csv_output")
    
    try:
        # 创建导入器实例
        importer = Neo4jCSVImporter(uri, user, password, database=database)

        # 从 excel_csv_output 导入
        if os.path.isdir(excel_csv_dir):
            importer.import_from_folder(excel_csv_dir)
        else:
            print(f"目录不存在: {excel_csv_dir}")
            
    except Exception as e:
        print(f"导入过程中发生错误: {str(e)}")
    finally:
        # 确保关闭数据库连接
        try:
            importer.close()
        except:
            pass