# 技术架构图 mock01 六层模型服务平台

该图描述模型服务平台的技术分层。

（1）应用接入层
应用接入层提供用户和系统入口。Web入口：包含管理控制台、模型调试页面、任务看板、报告查看页面。接口入口：包含 RESTful API、WebSocket、SDK接入、批处理入口。

（2）网关安全层
网关安全层负责统一入口治理。网关组件：包含 Nginx、Kong API网关、路由转发、限流策略。安全组件：包含 OAuth2认证、JWT令牌、访问控制、接口签名。

（3）服务编排层
服务编排层组织业务服务。模型服务：包含模型注册服务、模型版本服务、模型发布服务、模型回滚服务。任务服务：包含推理任务服务、训练任务服务、评估任务服务、队列调度服务。

（4）智能计算层
智能计算层承载算法运行。推理组件：包含 vLLM、TensorRT、ONNX Runtime、批量推理器。训练组件：包含 PyTorch、DeepSpeed、LoRA微调、评估脚本。

（5）数据存储层
数据存储层保存模型和任务数据。数据组件：包含 PostgreSQL、MinIO、Redis、Milvus、Elasticsearch。

（6）基础运维层
基础运维层提供技术底座。基础组件：包含 Kubernetes、Docker、Prometheus、Grafana、Harbor、日志采集器。

