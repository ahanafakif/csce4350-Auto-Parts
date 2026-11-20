
import { useEffect, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

const emptyEmployee = {
  first_name: "",
  last_name: "",
  job_title: "",
  department: "",
  email: "",
  phone: "",
  store_id: 1,
  role: "Clerk",
  username: "",
  password: "",
};

export default function Employees({ user }) {
  const [employees, setEmployees] = useState([]);
  const [report, setReport] = useState([]);
  const [form, setForm] = useState({
    ...emptyEmployee,
    store_id: user.store_id,
  });
  const [editingId, setEditingId] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  // Load employees and status report from PostgreSQL
  async function loadEmployees() {
    try {
      const response = await fetch("/api/employees");
      const data = await response.json();

      if (response.ok) {
        setEmployees(data);
      } else {
        setEmployees([]);
        setMessage(data.error || "Unable to load employees.");
      }
    } catch {
      setMessage("Unable to connect to server.");
    }
  }

  async function loadReport() {
    try {
      const response = await fetch("/api/employees/status-report");
      if (response.ok) {
        setReport(await response.json());
      }
    } catch {
      setMessage("Unable to load employee report.");
    }
  }

  useEffect(() => {
    const controller = new AbortController();

    async function loadInitialEmployees() {
      try {
        const response = await fetch("/api/employees", {
          signal: controller.signal,
        });
        const data = await response.json();

        if (controller.signal.aborted) return;

        if (!response.ok) {
          throw new Error(data.error || "Unable to load employees.");
        }

        setEmployees(data);
      } catch (err) {
        if (!controller.signal.aborted) {
          setMessage(err.message || "Unable to load employees.");
        }
      }
    }

    async function loadInitialReport() {
      try {
        const response = await fetch("/api/employees/status-report", {
          signal: controller.signal,
        });
        const data = await response.json();

        if (controller.signal.aborted) return;

        if (!response.ok) {
          throw new Error(data.error || "Unable to load employee report.");
        }

        setReport(data);
      } catch (err) {
        if (!controller.signal.aborted) {
          setMessage(err.message || "Unable to load employee report.");
        }
      }
    }

    loadInitialEmployees();
    loadInitialReport();

    return () => controller.abort();
  }, []);

  function handleChange(event) {
    const { name, value } = event.target;
    setForm({ ...form, [name]: value });
  }

  function resetForm() {
    setForm({ ...emptyEmployee, store_id: user.store_id });
    setEditingId(null);
    setShowForm(false);
  }

  // Open popup to create an employee
  function startAdding() {
    setForm({ ...emptyEmployee, store_id: user.store_id });
    setEditingId(null);
    setMessage("");
    setShowForm(true);
  }

  // Open popup to edit an employee
  function startEditing(employee) {
    setEditingId(employee.employee_id);
    setForm({
      ...employee,
      email: employee.email || "",
      phone: employee.phone || "",
      password: "",
    });
    setMessage("");
    setShowForm(true);
  }

  // Create or update an employee
  async function handleSubmit(event) {
    event.preventDefault();
    setMessage("");
    setLoading(true);

    const url = editingId
      ? `/api/employees/${editingId}`
      : "/api/employees";

    try {
      const response = await fetch(url, {
        method: editingId ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          store_id: Number(form.store_id),
        }),
      });

      const data = await response.json();

      if (response.ok) {
        setMessage(
          data.message ||
            (editingId
              ? "Employee updated successfully."
              : "Employee added successfully.")
        );
        resetForm();
        await loadEmployees();
        await loadReport();
      } else {
        setMessage(data.error || "Unable to save employee.");
      }
    } catch {
      setMessage("Unable to connect to server.");
    } finally {
      setLoading(false);
    }
  }

  // Change employee status
  async function changeStatus(employee, newStatus) {
    setMessage("");

    try {
      const response = await fetch(
        `/api/employees/${employee.employee_id}/status`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            employment_status: newStatus,
          }),
        }
      );

      const data = await response.json();
      setMessage(data.message || data.error);

      if (response.ok) {
        await loadEmployees();
        await loadReport();
      }
    } catch {
      setMessage("Unable to update employee status.");
    }
  }

  const fields = [
    ["first_name", "First Name"],
    ["last_name", "Last Name"],
    ["job_title", "Job Title"],
    ["department", "Department"],
    ["email", "Email"],
    ["phone", "Phone"],
    ["store_id", "Store ID"],
    ["username", "Username"],
  ];

  return (
    <main className="container">
      <h1>Employee Management</h1>
      <p>Manage employee records and employment status.</p>

      {message && !showForm && <p role="status">{message}</p>}

      <button
        type="button"
        onClick={startAdding}
        style={{ marginBottom: "20px" }}
      >
        Add Employee
      </button>

      <h2>Employee Directory</h2>

      {employees.length === 0 && <p>No employees available.</p>}

      {employees.map((employee) => (
        <div
          key={employee.employee_id}
          style={{
            border: "1px solid #aaa",
            borderRadius: "6px",
            padding: "15px",
            marginBottom: "12px",
          }}
        >
          <strong>
            {employee.first_name} {employee.last_name}
          </strong>

          <p>
            ID: {employee.employee_id} | Store: {employee.store_id}
          </p>

          <p>
            {employee.job_title} — {employee.department}
          </p>

          <p>
            Role: {employee.role} | Status: {employee.employment_status}
          </p>

          <p>Username: {employee.username}</p>

          {(user.role === "Admin" || employee.role !== "Admin") && (
            <>
              <button onClick={() => startEditing(employee)}>
                Edit
              </button>

              <label style={{ marginLeft: "12px" }}>
                Change Status:{" "}
                <select
                  value={employee.employment_status}
                  onChange={(e) =>
                    changeStatus(employee, e.target.value)
                  }
                >
                  <option value="Active">Active</option>
                  <option value="On Leave">On Leave</option>
                  <option value="Terminated">Terminated</option>
                </select>
              </label>
            </>
          )}
        </div>
      ))}

      {/* Popup for adding or editing employees */}
      {showForm && (
        <div
          onClick={resetForm}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 1000,
            background: "rgba(0, 0, 0, 0.5)",
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            padding: "20px",
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-label={editingId ? "Edit Employee" : "Add Employee"}
            onClick={(event) => event.stopPropagation()}
            style={{
              background: "white",
              color: "black",
              borderRadius: "8px",
              padding: "24px",
              width: "100%",
              maxWidth: "500px",
              maxHeight: "85vh",
              overflowY: "auto",
              boxShadow: "0 8px 32px rgba(0, 0, 0, 0.2)",
            }}
          >
            <h2>
              {editingId ? "Edit Employee" : "Add New Employee"}
            </h2>

            {message && <p role="status">{message}</p>}

            <form
              onSubmit={handleSubmit}
              style={{
                display: "grid",
                gap: "12px",
              }}
            >
              {fields.map(([name, label]) => (
                <label key={name}>
                  {label}
                  <input
                    name={name}
                    type={
                      name === "store_id"
                        ? "number"
                        : name === "email"
                          ? "email"
                          : "text"
                    }
                    value={form[name] ?? ""}
                    readOnly={
                      name === "store_id" &&
                      user.role !== "Admin"
                    }
                    onChange={handleChange}
                    required={
                      !["email", "phone"].includes(name)
                    }
                  />
                </label>
              ))}

              <label>
                Employee Role
                <select
                  name="role"
                  value={form.role}
                  onChange={handleChange}
                >
                  <option value="Clerk">Clerk</option>
                  <option value="Manager">Manager</option>
                  {user.role === "Admin" && (
                    <option value="Admin">Admin</option>
                  )}
                </select>
              </label>

              {!editingId && (
                <label>
                  Initial Password
                  <input
                    type="password"
                    name="password"
                    value={form.password}
                    onChange={handleChange}
                    minLength={8}
                    required
                  />
                </label>
              )}

              <div
                style={{
                  display: "flex",
                  gap: "10px",
                  marginTop: "10px",
                }}
              >
                <button type="submit" disabled={loading}>
                  {loading
                    ? "Saving..."
                    : editingId
                      ? "Save Changes"
                      : "Add Employee"}
                </button>

                <button
                  type="button"
                  onClick={resetForm}
                  disabled={loading}
                >
                  Cancel
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Employee status report with improved spacing */}
      <h2
        style={{
          marginTop: "30px",
          marginBottom: "15px",
        }}
      >
        Employee Status Report
      </h2>

      <table
        style={{
          borderCollapse: "collapse",
          width: "100%",
          maxWidth: "550px",
          textAlign: "left",
        }}
      >
        <thead>
          <tr style={{ borderBottom: "2px solid #ccc" }}>
            <th style={{ padding: "10px 16px" }}>Store</th>
            <th style={{ padding: "10px 16px" }}>Status</th>
            <th style={{ padding: "10px 16px" }}>Count</th>
          </tr>
        </thead>

        <tbody>
          {report.map((row, index) => (
            <tr
              key={index}
              style={{ borderBottom: "1px solid #ddd" }}
            >
              <td style={{ padding: "10px 16px" }}>
                {row.store_name}
              </td>
              <td style={{ padding: "10px 16px" }}>
                {row.employment_status}
              </td>
              <td style={{ padding: "10px 16px" }}>
                {row.employee_count}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
