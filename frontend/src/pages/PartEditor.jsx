
import { useEffect, useState } from "react";
import { api, errorText } from "../api/client";

const empty = {
  part_number: "",
  part_name: "",
  description: "",
  category: "",
  manufacturer: "",
  condition: "New",
  list_price: "",
  supplier_id: "",
  is_discontinued: false,
};

// Create/edit parts (A2). Manager and Admin only.
export default function PartEditor() {
  const [parts, setParts] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [form, setForm] = useState({ ...empty });
  const [editingId, setEditingId] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [message, setMessage] = useState("");
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  async function loadParts() {
    const result = await api("/api/parts?include_discontinued=1");
    if (result.ok) {
      setParts(result.data);
    } else {
      setMessage(errorText(result, "Unable to load parts."));
    }
  }

  useEffect(() => {
    async function init() {
      const result = await api("/api/suppliers");
      if (result.ok) setSuppliers(result.data);
      loadParts();
    }
    init();
  }, []);

  function change(event) {
    const { name, value, type, checked } = event.target;
    setForm({
      ...form,
      [name]: type === "checkbox" ? checked : value,
    });
  }

  // Open popup with empty fields
  function startAdd() {
    setEditingId(null);
    setForm({ ...empty });
    setMessage("");
    setFormError("");
    setShowForm(true);
  }

  // Open popup with existing part information
  function startEdit(part) {
    setEditingId(part.part_id);
    setForm({
      ...part,
      description: part.description || "",
      manufacturer: part.manufacturer || "",
      supplier_id: part.supplier_id ?? "",
    });
    setMessage("");
    setFormError("");
    setShowForm(true);
  }

  // Close popup and clear form
  function reset() {
    setEditingId(null);
    setForm({ ...empty });
    setFormError("");
    setShowForm(false);
  }

  async function submit(event) {
    event.preventDefault();
    setFormError("");
    setSaving(true);

    const body = {
      part_number: form.part_number,
      part_name: form.part_name,
      description: form.description,
      category: form.category,
      manufacturer: form.manufacturer,
      condition: form.condition,
      list_price: form.list_price,
      supplier_id:
        form.supplier_id === "" ? null : Number(form.supplier_id),
      is_discontinued: form.is_discontinued,
    };

    try {
      const result = editingId
        ? await api(`/api/parts/${editingId}`, {
            method: "PATCH",
            body,
          })
        : await api("/api/parts", {
            method: "POST",
            body,
          });

      if (result.ok) {
        setMessage(editingId ? "Part updated." : "Part created.");
        reset();
        await loadParts();
      } else {
        setFormError(errorText(result, "Unable to save part."));
      }
    } catch {
      setFormError("Unable to connect to server.");
    } finally {
      setSaving(false);
    }
  }

  const inputStyle = {
    width: "100%",
    marginTop: "5px",
  };

  const labelStyle = {
    display: "block",
    fontWeight: "bold",
    fontSize: "14px",
  };

  return (
    <main className="container">
      <h1>Part Catalog Maintenance</h1>
      <p>Manage the parts available in the product catalog.</p>

      {message && <p role="status">{message}</p>}

      {/* Button to open Add Part popup */}
      <button
        type="button"
        onClick={startAdd}
        style={{ marginBottom: "20px" }}
      >
        Add Part
      </button>

      <h2>Parts Directory</h2>

      {/* Existing parts table */}
      <table>
        <thead>
          <tr>
            <th>Part #</th>
            <th>Name</th>
            <th>Price</th>
            <th>Status</th>
            <th>Action</th>
          </tr>
        </thead>

        <tbody>
          {parts.map((p) => (
            <tr key={p.part_id}>
              <td>{p.part_number}</td>
              <td>{p.part_name}</td>
              <td>${p.list_price}</td>
              <td>
                {p.is_discontinued ? "Discontinued" : "Active"}
              </td>
              <td>
                <button
                  type="button"
                  onClick={() => startEdit(p)}
                >
                  Edit
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {parts.length === 0 && <p>No parts available.</p>}

      {/* Popup for adding or editing parts */}
      {showForm && (
        <div
          onClick={saving ? undefined : reset}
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
            aria-label={editingId ? "Edit Part" : "Add Part"}
            onClick={(event) => event.stopPropagation()}
            style={{
              background: "white",
              color: "#182230",
              borderRadius: "8px",
              padding: "24px",
              width: "100%",
              maxWidth: "500px",
              maxHeight: "85vh",
              overflowY: "auto",
              boxShadow: "0 8px 32px rgba(0, 0, 0, 0.2)",
            }}
          >
            <h2 style={{ marginTop: 0, marginBottom: "20px" }}>
              {editingId ? "Edit Part" : "Add New Part"}
            </h2>

            {formError && (
              <p role="alert" style={{ color: "#a32323" }}>
                {formError}
              </p>
            )}

            <form
              onSubmit={submit}
              style={{
                display: "grid",
                gap: "14px",
              }}
            >
              <label style={labelStyle}>
                Part Number
                <input
                  name="part_number"
                  value={form.part_number}
                  onChange={change}
                  required
                  style={inputStyle}
                />
              </label>

              <label style={labelStyle}>
                Part Name
                <input
                  name="part_name"
                  value={form.part_name}
                  onChange={change}
                  required
                  style={inputStyle}
                />
              </label>

              <label style={labelStyle}>
                Category
                <input
                  name="category"
                  value={form.category}
                  onChange={change}
                  required
                  style={inputStyle}
                />
              </label>

              <label style={labelStyle}>
                Manufacturer
                <input
                  name="manufacturer"
                  value={form.manufacturer}
                  onChange={change}
                  style={inputStyle}
                />
              </label>

              <label style={labelStyle}>
                Description
                <textarea
                  name="description"
                  value={form.description}
                  onChange={change}
                  rows={3}
                  style={inputStyle}
                />
              </label>

              <label style={labelStyle}>
                Condition
                <select
                  name="condition"
                  value={form.condition}
                  onChange={change}
                  style={inputStyle}
                >
                  <option value="New">New</option>
                  <option value="Rebuilt">Rebuilt</option>
                </select>
              </label>

              <label style={labelStyle}>
                List Price ($)
                <input
                  name="list_price"
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={form.list_price}
                  onChange={change}
                  required
                  style={inputStyle}
                />
              </label>

              <label style={labelStyle}>
                Supplier
                <select
                  name="supplier_id"
                  value={form.supplier_id}
                  onChange={change}
                  required
                  style={inputStyle}
                >
                  <option value="">Select supplier</option>
                  {suppliers.map((s) => (
                    <option
                      key={s.supplier_id}
                      value={s.supplier_id}
                    >
                      {s.supplier_name}
                    </option>
                  ))}
                </select>
              </label>

              <label
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "8px",
                }}
              >
                <input
                  name="is_discontinued"
                  type="checkbox"
                  checked={form.is_discontinued}
                  onChange={change}
                />
                Discontinued
              </label>

              {/* Popup action buttons */}
              <div
                style={{
                  display: "flex",
                  gap: "10px",
                  marginTop: "10px",
                }}
              >
                <button type="submit" disabled={saving}>
                  {saving
                    ? "Saving..."
                    : editingId
                      ? "Save Changes"
                      : "Create Part"}
                </button>

                <button
                  type="button"
                  onClick={reset}
                  disabled={saving}
                >
                  Cancel
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </main>
  );
}
