import { useEffect, useState } from "react";
import { api, errorText } from "../api/client";

// Public parts catalog: search, store stock and part detail (A1)
export default function Catalog({ user }) {
  const isEmployee = user?.account_type === "employee";
  const [stores, setStores] = useState([]);
  const [storeId, setStoreId] = useState("");
  const [filters, setFilters] = useState({ q: "", category: "", condition: "" });
  const [includeDiscontinued, setIncludeDiscontinued] = useState(false);
  const [parts, setParts] = useState([]);
  const [detail, setDetail] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    async function loadStores() {
      const result = await api("/api/stores");
      if (result.ok) setStores(result.data);
    }
    async function loadPreferred() {
      if (user?.account_type !== "customer") return;
      const result = await api("/api/customers/me");
      if (result.ok && result.data.preferred_store_id) {
        setStoreId(String(result.data.preferred_store_id));
      }
    }
    loadStores();
    loadPreferred();
  }, [user]);

  async function search(event) {
    event?.preventDefault();
    const params = new URLSearchParams();
    if (filters.q.trim()) params.set("q", filters.q.trim());
    if (filters.category.trim()) params.set("category", filters.category.trim());
    if (filters.condition) params.set("condition", filters.condition);
    if (storeId) params.set("store_id", storeId);
    if (includeDiscontinued) params.set("include_discontinued", "1");

    const result = await api(`/api/parts?${params}`);
    if (result.ok) {
      setParts(result.data);
      setMessage(result.data.length ? "" : "No parts matched your search.");
    } else {
      setParts([]);
      setMessage(errorText(result, "Unable to search parts."));
    }
  }

  // Re-run the search when the store or discontinued toggle changes
  useEffect(() => {
    search();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storeId, includeDiscontinued]);

  async function showDetail(partId) {
    const result = await api(`/api/parts/${partId}`);
    if (result.ok) setDetail(result.data);
    else setMessage(errorText(result, "Unable to load part."));
  }

  function stockLabel(part) {
    if (!storeId) return "Choose a store";
    if (!part.stocked) return "Not stocked at this store";
    return part.quantity_on_hand === 0
      ? "Out of stock"
      : `${part.quantity_on_hand} in stock`;
  }

  if (detail) {
    return (
      <main className="container">
        <button onClick={() => setDetail(null)}>← Back to results</button>
        <h1>{detail.part_name}</h1>
        {detail.is_discontinued && <p><strong>Discontinued</strong></p>}
        <p>Part number: {detail.part_number}</p>
        <p>Category: {detail.category} | Condition: {detail.condition}</p>
        {detail.manufacturer && <p>Manufacturer: {detail.manufacturer}</p>}
        <p>Price: ${detail.list_price}</p>
        {detail.description && <p>{detail.description}</p>}
        <h3>Availability by store</h3>
        <table>
          <thead>
            <tr><th>Store</th><th>City</th><th>Stock</th></tr>
          </thead>
          <tbody>
            {detail.stock.map((s) => (
              <tr key={s.store_id}>
                <td>{s.store_name}</td>
                <td>{s.city}</td>
                <td>
                  {!s.stocked
                    ? "Not stocked"
                    : s.quantity_on_hand === 0
                      ? "Out of stock"
                      : s.quantity_on_hand}
                  {isEmployee && s.shelf_location ? ` (${s.shelf_location})` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </main>
    );
  }

  return (
    <main className="container">
      <h1>Parts Catalog</h1>

      <form onSubmit={search} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <input
          placeholder="Search name or part number"
          value={filters.q}
          onChange={(e) => setFilters({ ...filters, q: e.target.value })}
        />
        <input
          placeholder="Category"
          value={filters.category}
          onChange={(e) => setFilters({ ...filters, category: e.target.value })}
        />
        <select
          value={filters.condition}
          onChange={(e) => setFilters({ ...filters, condition: e.target.value })}
        >
          <option value="">Any condition</option>
          <option value="New">New</option>
          <option value="Rebuilt">Rebuilt</option>
        </select>
        <select value={storeId} onChange={(e) => setStoreId(e.target.value)}>
          <option value="">Select a store</option>
          {stores.map((s) => (
            <option key={s.store_id} value={s.store_id}>
              {s.store_name} - {s.city}
            </option>
          ))}
        </select>
        {isEmployee && (
          <label>
            <input
              type="checkbox"
              checked={includeDiscontinued}
              onChange={(e) => setIncludeDiscontinued(e.target.checked)}
            />{" "}
            Show discontinued
          </label>
        )}
        <button type="submit">Search</button>
      </form>

      {message && <p role="alert">{message}</p>}

      <table>
        <thead>
          <tr>
            <th>Part #</th><th>Name</th><th>Category</th>
            <th>Condition</th><th>Price</th><th>Availability</th><th />
          </tr>
        </thead>
        <tbody>
          {parts.map((part) => (
            <tr key={part.part_id}>
              <td>{part.part_number}</td>
              <td>
                {part.part_name}
                {part.is_discontinued && " (Discontinued)"}
              </td>
              <td>{part.category}</td>
              <td>{part.condition}</td>
              <td>${part.list_price}</td>
              <td>{stockLabel(part)}</td>
              <td>
                <button onClick={() => showDetail(part.part_id)}>Details</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
