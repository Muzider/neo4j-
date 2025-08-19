import pandas as pd
import csv
import os
from neo4j_utils import Neo4jDatabase
import uuid

class ExcelProcessorAndImporter:
    def __init__(self, excel_file_path, neo4j_uri, neo4j_user, neo4j_password):
        """
        初始化Excel处理器和导入器
        """
        self.excel_file_path = excel_file_path
        self.neo4j_uri = neo4j_uri
        self.neo4j_user = neo4j_user
        self.neo4j_password = neo4j_password
        self.nodes = []
        self.relationships = []
        self.node_ids = {}
        
    def read_excel_file(self):
        """
        读取Excel文件数据
        """
        print(f"开始读取Excel文件: {self.excel_file_path}")
        try:
            # 读取Excel文件
            df = pd.read_excel(self.excel_file_path)
            print(f"成功读取文件，共 {len(df)} 行数据")
            return df
        except Exception as e:
            print(f"读取Excel文件失败: {str(e)}")
            raise
    
    def process_data(self):
        """
        处理数据，识别实体和关系
        """
        df = self.read_excel_file()
        
        current_segment = None
        
        for index, row in df.iterrows():
            # 获取当前行数据
            segment = row['典型分段']
            process = row['作业工序']
            craft = row['工种']
            quantity = row['物量']
            unit = row['单位']
            
            # 处理典型分段（如果有新的分段值）
            if pd.notna(segment):
                current_segment = segment
                
            # 确保当前有分段
            if current_segment is None:
                continue
            
            # 创建或获取实体ID
            segment_id = self._get_or_create_node_id(current_segment, 'Segment')
            process_id = self._get_or_create_node_id(process, 'Process')
            craft_id = self._get_or_create_node_id(craft, 'Craft')
            
            # 添加关系
            # 分段包含工序
            self._add_relationship(segment_id, process_id, 'HAS_PROCESS', f'{current_segment}包含{process}')
            # 工序使用工种
            self._add_relationship(process_id, craft_id, 'USES_CRAFT', f'{process}需要{craft}工种，物量: {quantity}{unit}')
        
        print(f"数据处理完成，共识别 {len(self.nodes)} 个实体，{len(self.relationships)} 个关系")
    
    def _get_or_create_node_id(self, name, node_type):
        """
        获取或创建节点ID
        """
        # 创建唯一键
        node_key = f"{node_type}_{name}"
        
        # 如果节点已存在，直接返回ID
        if node_key in self.node_ids:
            return self.node_ids[node_key]
        
        # 否则创建新节点
        node_id = f"{node_type.lower()}_{uuid.uuid4().hex[:8]}"  # 使用UUID生成唯一ID
        
        # 添加到节点列表
        self.nodes.append({
            'id': node_id,
            'label': node_type,
            'name': name
        })
        
        # 记录节点ID
        self.node_ids[node_key] = node_id
        
        return node_id
    
    def _add_relationship(self, start_id, end_id, rel_type, description):
        """
        添加关系
        """
        self.relationships.append({
            'start_id': start_id,
            'end_id': end_id,
            'type': rel_type,
            'description': description
        })
    
    def generate_csv_files(self):
        """
        生成CSV文件
        """
        print("开始生成CSV文件...")
        
        # 确保输出目录存在
        output_dir = "excel_csv_output"
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        # 生成节点CSV
        nodes_csv_path = os.path.join(output_dir, "nodes.csv")
        with open(nodes_csv_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['id:ID', 'label:LABEL', 'name']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            
            writer.writeheader()
            for node in self.nodes:
                writer.writerow({
                    'id:ID': node['id'],
                    'label:LABEL': node['label'],
                    'name': node['name']
                })
        
        print(f"节点CSV文件生成完成: {nodes_csv_path}")
        
        # 生成关系CSV
        relationships_csv_path = os.path.join(output_dir, "relationships.csv")
        with open(relationships_csv_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [':START_ID', ':END_ID', ':TYPE', 'description']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            
            writer.writeheader()
            for rel in self.relationships:
                writer.writerow({
                    ':START_ID': rel['start_id'],
                    ':END_ID': rel['end_id'],
                    ':TYPE': rel['type'],
                    'description': rel['description']
                })
        
        print(f"关系CSV文件生成完成: {relationships_csv_path}")
        
        return nodes_csv_path, relationships_csv_path
    
    def import_to_neo4j(self):
        """
        导入数据到Neo4j
        """
        try:
            # 创建数据库连接
            print(f"开始连接Neo4j数据库: {self.neo4j_uri}")
            db = Neo4jDatabase(self.neo4j_uri, self.neo4j_user, self.neo4j_password)
            
            # 导入节点
            print("开始导入节点数据...")
            node_success_count = 0
            node_error_count = 0
            
            for node in self.nodes:
                entity = {
                    "name": node['id'],
                    "type": node['label'],
                    "description": node['name']
                }
                
                if db.create_or_update_entity(entity):
                    node_success_count += 1
                else:
                    node_error_count += 1
                
                # 显示进度
                if (node_success_count + node_error_count) % 50 == 0:
                    print(f"已导入 {node_success_count + node_error_count}/{len(self.nodes)} 个节点...")
            
            print(f"节点导入完成 - 成功: {node_success_count}, 失败: {node_error_count}")
            
            # 导入关系
            print("开始导入关系数据...")
            rel_success_count = 0
            rel_error_count = 0
            
            for rel in self.relationships:
                relation = {
                    "source": rel['start_id'],
                    "target": rel['end_id'],
                    "type": rel['type'],
                    "description": rel['description']
                }
                
                if db.create_or_update_relation(relation):
                    rel_success_count += 1
                else:
                    rel_error_count += 1
                
                # 显示进度
                if (rel_success_count + rel_error_count) % 50 == 0:
                    print(f"已导入 {rel_success_count + rel_error_count}/{len(self.relationships)} 个关系...")
            
            print(f"关系导入完成 - 成功: {rel_success_count}, 失败: {rel_error_count}")
            
        except Exception as e:
            print(f"导入Neo4j数据库失败: {str(e)}")
            raise
        finally:
            # 确保关闭数据库连接
            try:
                db.close()
            except:
                pass
    
    def run(self):
        """
        执行完整流程
        """
        try:
            # 处理数据
            self.process_data()
            
            # 生成CSV文件
            nodes_csv_path, relationships_csv_path = self.generate_csv_files()
            
            # 导入到Neo4j
            print("\n开始导入数据到Neo4j...")
            self.import_to_neo4j()
            
            print("\n数据处理和导入完成！")
            print(f"实体数量: {len(self.nodes)}")
            print(f"关系数量: {len(self.relationships)}")
            print(f"生成的CSV文件保存在: {os.path.abspath('excel_csv_output')}")
            
        except Exception as e:
            print(f"处理过程中发生错误: {str(e)}")
            raise

if __name__ == '__main__':
    # 配置参数
    EXCEL_FILE_PATH = "标准作业工序.xlsx"
    NEO4J_URI = "bolt://localhost:7687"
    NEO4J_USER = "neo4j"
    NEO4J_PASSWORD = "19940806lxp"  # 请根据实际情况修改密码
    
    # 创建处理器并运行
    processor = ExcelProcessorAndImporter(
        EXCEL_FILE_PATH,
        NEO4J_URI,
        NEO4J_USER,
        NEO4J_PASSWORD
    )
    processor.run()