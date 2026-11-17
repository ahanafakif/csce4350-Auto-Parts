import { useEffect, useState } from "react";
import { api, errorText } from "../api/client";

const empty = {
  part_number: "", part_name: "", description: "", category: "",
  manufacturer: "", condition: "New", list_price: "", supplier_id: "",
  is_discontinued: false,
};

// Create/edit parts (A2). Manager and Admin only.
export default function PartEditor() {
  const [parts, setParts] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [form, setForm] = useState({ ...empty });
  const [editingId, setEditingId] = useState(null);
  const [message, setMessage] = useState("");

  async function loadParts() {
    const result = await api("/api/parts?include_discontinued=1");
    if (result.ok) setParts(result.data);
    else setMessage(errorText(result, "Unable to load parts."));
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
    setForm({ ...form, [name]: type === "checkbox" ? checked : value });
  }

  function startEdit(part) {
    setEditingId(part.part_id);
    setForm({
      ...part,
      description: part.description || "",
      manufacturer: part.manufacturer || "",
      supplier_id: part.supplier_id ?? "",
    });
    setMessage("");
  }

  function reset() {
    setEditingId(null);
    setForm({ ...empty });
  }

  async function submit(event) {
    event.preventDefault();
    const body = {
      part_number: form.part_number,
      part_name: form.part_name,
      description: form.description,
      category: form.category,
      manufacturer: form.manufacturer,
      condition: form.condition,
      list_price: form.list_price,
      supplier_id: form.supplier_id === "" ? null : Number(form.supplier_id),
      is_discontinued: form.is_discontinued,
    };
    const result = editingId
      ? await api(`/api/parts/${editingId}`, { method: "PATCH", body })
      : await api("/api/parts", { method: "POST", body });

    if (result.ok) {
      setMessage(editingId ? "Part updated." : "Part created.");
      reset();
      loadParts();
    } else {
      setMessage(errorText(result, "Unable to save part."));
    }
  }

  return (
    <main className="container">
      <h1>Part Catalog Maintenance</h1>
      {message && <p role="alert">{message}</p>}

      <form onSubmit={submit} style={{ display: "grid", gap: 8, maxWidth: 480 }}>
        <h3>{editingId ? "Edit part" : "Add part"}</h3>
        <input name="part_number" placeholder="Part number" value={form.part_number} onChange={change} required />
        <input name="part_name" placeholder="Part name" value={form.part_name} onChange={change} required />
        <input name="category" placeholder="Category" value={form.category} onChange={change} required />
        <input name="manufacturer" placeholder="Manufacturer" value={form.manufacturer} onChange={change} />
        <textarea name="description" placeholder="Description" value={form.description} onChange={change} />
        <select name="condition" value={form.condition} onChange={change}>
          <option value="New">New</option>
          <option value="Rebuilt">Rebuilt</option>
        </select>
        <input name="list_price" type="number" step="0.01" min="0.01" placeholder="List price" value={form.list_price} onChange={change} required />
        <select name="supplier_id" value={form.supplier_id} onChange={change} required>
          <option value="">Select supplier</option>
          {suppliers.map((s) => (
            <option key={s.supplier_id} value={s.supplier_id}>{s.supplier_name}</option>
          ))}
        </select>
        <label>
          <input name="is_discontinued" type="checkbox" checked={form.is_discontinued} onChange={change} />{" "}
          Discontinued
        </label>
        <div>
          <button type="submit">{editingId ? "Save changes" : "Create part"}</button>{" "}
          {editingId && <button type="button" onClick={reset}>Cancel</button>}
        </div>
      </form>

      <table>
        <thead>
          <tr><th>Part #</th><th>Name</th><th>Price</th><th>Status</th><th /></tr>
        </thead>
        <tbody>
          {parts.map((p) => (
            <tr key={p.part_id}>
              <td>{p.part_number}</td>
              <td>{p.part_name}</td>
              <td>${p.list_price}</td>
              <td>{p.is_discontinued ? "Discontinued" : "Active"}</td>
              <td><button onClick={() => startEdit(p)}>Edit</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
