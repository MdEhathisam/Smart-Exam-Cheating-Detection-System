from copy import deepcopy


class InMemoryLogStore:
	def __init__(self):
		self.audit_logs = []
		self.system_logs = []

	def add_audit_log(self, entry):
		self.audit_logs.insert(0, deepcopy(entry))
		return deepcopy(entry)

	def add_system_log(self, entry):
		self.system_logs.insert(0, deepcopy(entry))
		return deepcopy(entry)

	def get_audit_logs(self):
		return [deepcopy(entry) for entry in self.audit_logs]

	def get_system_logs(self):
		return [deepcopy(entry) for entry in self.system_logs]


log_store = InMemoryLogStore()
