from neo4j import GraphDatabase
from typing import Dict, List, Optional

class Neo4jDatabase:
    def __init__(self, uri: str, user: str, password: str, database: Optional[str] = None):
        """
        初始化Neo4j数据库连接
        """
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self.database = database
        self._init_constraints()

    def _init_constraints(self):
        """
        初始化数据库约束
        """
        # 在指定数据库上创建约束（如果提供了数据库名）
        if self.database:
            session_context = self.driver.session(database=self.database)
        else:
            session_context = self.driver.session()

        with session_context as session:
            # 创建Entity节点的name属性唯一性约束
            session.run("""
                CREATE CONSTRAINT IF NOT EXISTS
                FOR (n:Entity) REQUIRE n.name IS UNIQUE
            """)

    def close(self):
        """
        关闭数据库连接
        """
        self.driver.close()

    def create_or_update_entity(self, entity: Dict):
        """
        创建或更新实体
        """
        # 清理实体类型名称，确保它是一个有效的标签
        entity_type = ''.join(c if c.isalnum() else '_' for c in entity['type'])
        if not entity_type[0].isalpha():
            entity_type = 'T_' + entity_type

        # 分两步进行：先创建或查找实体，然后更新其属性和标签
        create_query = """
        MERGE (e:Entity {name: $name})
        RETURN e
        """

        update_query = """
        MATCH (e:Entity {{name: $name}})
        SET e:{entity_type}
        SET e.description = $description,
            e.type = $raw_type,
            e.updated_at = datetime()
        RETURN e.name as name
        """.format(entity_type=entity_type)

        try:
            if self.database:
                session_context = self.driver.session(database=self.database)
            else:
                session_context = self.driver.session()

            with session_context as session:
                # 第一步：确保实体存在
                session.run(create_query, name=entity['name'])

                # 第二步：更新实体的属性和标签
                result = session.run(
                    update_query,
                    name=entity['name'],
                    description=entity['description'],
                    raw_type=entity['type']
                )

                # 验证是否成功更新
                record = result.single()
                if not record or record.get('name') != entity['name']:
                    raise Exception(f"实体更新失败: {entity['name']}")
                return True

        except Exception as e:
            print(f"数据库操作出错 - 创建/更新实体: {entity['name']}, 错误: {str(e)}")
            return False

    def create_or_update_relation(self, relation: Dict):
        """
        创建或更新关系
        """
        # 清理关系类型名称
        relation_type = ''.join(c if c.isalnum() else '_' for c in relation['type'])
        if not relation_type[0].isalpha():
            relation_type = 'R_' + relation_type

        # 首先检查实体是否存在
        check_query = """
        MATCH (source:Entity {name: $source_name})
        MATCH (target:Entity {name: $target_name})
        RETURN source, target
        """

        # 删除旧的关系（如果存在）
        delete_query = """
        MATCH (source:Entity {{name: $source_name}})-[r:{relation_type}]->(target:Entity {{name: $target_name}})
        DELETE r
        """.format(relation_type=relation_type)

        # 创建新的关系
        create_query = """
        MATCH (source:Entity {{name: $source_name}})
        MATCH (target:Entity {{name: $target_name}})
        CREATE (source)-[r:{relation_type}]->(target)
        SET r.description = $description,
            r.created_at = datetime(),
            r.type = $raw_type
        RETURN r.description as description
        """.format(relation_type=relation_type)

        try:
            if self.database:
                session_context = self.driver.session(database=self.database)
            else:
                session_context = self.driver.session()

            with session_context as session:
                # 检查实体是否存在
                check_result = session.run(
                    check_query,
                    source_name=relation['source'],
                    target_name=relation['target']
                ).single()

                if not check_result:
                    raise Exception(f"源实体或目标实体不存在: {relation['source']} -> {relation['target']}")

                # 删除旧的关系
                session.run(
                    delete_query,
                    source_name=relation['source'],
                    target_name=relation['target']
                )

                # 创建新的关系
                result = session.run(
                    create_query,
                    source_name=relation['source'],
                    target_name=relation['target'],
                    description=relation['description'],
                    raw_type=relation['type']
                )

                # 验证是否成功创建
                if not result.single():
                    raise Exception("关系创建失败")
                return True

        except Exception as e:
            print(f"数据库操作出错 - 创建/更新关系: {relation['source']} -> {relation['target']}, 错误: {str(e)}")
            return False

    def get_entity_description(self, entity_name: str) -> str:
        """
        获取实体的描述信息
        """
        query = """
        MATCH (e:Entity {name: $name})
        RETURN e.description
        """
        
        if self.database:
            session_context = self.driver.session(database=self.database)
        else:
            session_context = self.driver.session()

        with session_context as session:
            result = session.run(query, name=entity_name)
            record = result.single()
            return record[0] if record else None

    def get_relation_description(self, source: str, target: str, rel_type: str) -> str:
        """
        获取关系的描述信息
        """
        query = """
        MATCH (source:Entity {{name: $source_name}})-[r:{rel_type}]->(target:Entity {{name: $target_name}})
        RETURN r.description
        """.format(rel_type=rel_type)
        
        if self.database:
            session_context = self.driver.session(database=self.database)
        else:
            session_context = self.driver.session()

        with session_context as session:
            result = session.run(query, 
                               source_name=source,
                               target_name=target)
            record = result.single()
            return record[0] if record else None
        
if __name__ == '__main__':
    # 简单连通性测试（默认库）
    db = Neo4jDatabase("bolt://localhost:7687", "neo4j", "19940806lxp")
    entity_dict_1 = {
        "name": "实体1",
        "type": "实体类型1",
        "description": "实体1的描述信息"
    }
    db.create_or_update_entity(entity_dict_1)
    entity_dict_2 = {
        "name": "实体2",
        "type": "实体类型2",
        "description": "实体1的描述信息"
    }
    db.create_or_update_entity(entity_dict_2)
    relation_dict = {
        "source": "实体1",
        "target": "实体2",
        "type": "关系类型1",
        "description": "关系1的描述信息"
    }
    db.create_or_update_relation(relation_dict)
    relation = db.get_relation_description("实体1", "实体2", "关系类型1")
    print(relation)
    db.close()
