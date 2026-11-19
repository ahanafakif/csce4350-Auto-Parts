import { useEffect, useRef, useState } from "react";
import { api, errorText } from "../api/client";

// Public parts catalog: search, store stock and part detail (A1)
export default function Catalog({ user }) {
  const isEmployee = user?.account_type === "employee";
  const [stores, setStores] = useState([]);
  const [storeId, setStoreId] = useState("");
  const [filters, setFilters] = useState({
    q: "",
    category: "",
    condition: "",
  });
  const [includeDiscontinued, setIncludeDiscontinued] = useState(false);
  const [parts, setParts] = useState([]);
  const [detail, setDetail] = useState(null);
  const [message, setMessage] = useState("");
  const [adding, setAdding] = useState(false);
  const [loadedStoreId, setLoadedStoreId] = useState(null);
  const addingRef = useRef(false);
  const searchSequence = useRef(0);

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

    const requestId = ++searchSequence.current;
    const requestedStore = storeId;

    setLoadedStoreId(null);

    const params = new URLSearchParams();
    if (filters.q.trim()) params.set("q", filters.q.trim());
    if (filters.category.trim()) {
      params.set("category", filters.category.trim());
    }
    if (filters.condition) params.set("condition", filters.condition);
    if (requestedStore) params.set("store_id", requestedStore);
    if (includeDiscontinued) params.set("include_discontinued", "1");

    const result = await api(`/api/parts?${params}`);

    // Ignore older searches that finish after a newer search.
    if (requestId !== searchSequence.current) return;

    if (result.ok) {
      setParts(result.data);
      setLoadedStoreId(requestedStore);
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

  async function addToCart(part) {
    if (
      addingRef.current ||
      user?.account_type !== "customer" ||
      !storeId ||
      loadedStoreId !== storeId
    ) {
      return;
    }

    const selectedStoreId = Number(storeId);
    addingRef.current = true;
    setAdding(true);
    setMessage("");

    try {
      // Recheck this store's current stock before changing the cart.
      const result = await api(
        `/api/checkout/parts?store_id=${selectedStoreId}`,
      );

      if (!result.ok) {
        throw new Error(errorText(result, "Unable to check availability."));
      }

      const currentPart = result.data.parts.find(
        (item) => item.part_id === part.part_id,
      );

      if (
        !currentPart ||
        !currentPart.stocked ||
        !(currentPart.stock > 0) ||
        part.is_discontinued
      ) {
        throw new Error("This part is currently unavailable at this store.");
      }

      const cartKey = "autoparts-store-cart-v2";
      const raw = localStorage.getItem(cartKey);
      let cart = { storeId: selectedStoreId, lines: [] };

      if (raw !== null) {
        let saved;

        try {
          saved = JSON.parse(raw);
        } catch {
          throw new Error(
            "The saved cart could not be read. Open Cart / Checkout to review it.",
          );
        }

        const valid =
          saved &&
          (saved.storeId === null ||
            (Number.isSafeInteger(saved.storeId) && saved.storeId > 0)) &&
          Array.isArray(saved.lines) &&
          (saved.storeId !== null || saved.lines.length === 0) &&
          saved.lines.every(
            (line) =>
              line &&
              Number.isSafeInteger(line.part_id) &&
              line.part_id > 0 &&
              Number.isSafeInteger(line.quantity) &&
              line.quantity >= 1 &&
              line.quantity <= 999,
          ) &&
          new Set(saved.lines.map((line) => line.part_id)).size ===
            saved.lines.length;

        if (!valid) {
          throw new Error(
            "The saved cart needs review. Open Cart / Checkout first.",
          );
        }

        cart = saved;
      }

      if (cart.storeId !== selectedStoreId) {
        if (
          cart.lines.length > 0 &&
          !window.confirm(
            "Your cart contains items from another store. " +
              "Replace those items and start a cart for this store?",
          )
        ) {
          setMessage("Your existing cart was kept unchanged.");
          return;
        }

        cart = { storeId: selectedStoreId, lines: [] };
      }

      const existing = cart.lines.find((line) => line.part_id === part.part_id);
      const nextQuantity = (existing?.quantity ?? 0) + 1;

      if (nextQuantity > Math.min(currentPart.stock, 999)) {
        throw new Error(
          "Your cart already contains the maximum available quantity.",
        );
      }

      if (!existing && cart.lines.length >= 100) {
        throw new Error("A cart can contain at most 100 different parts.");
      }

      const lines = existing
        ? cart.lines.map((line) =>
            line.part_id === part.part_id
              ? { ...line, quantity: nextQuantity }
              : line,
          )
        : [...cart.lines, { part_id: part.part_id, quantity: 1 }];

      localStorage.setItem(
        cartKey,
        JSON.stringify({ storeId: selectedStoreId, lines }),
      );

      setMessage(
        `${part.part_name} added. Cart quantity: ${nextQuantity}. ` +
          "Open Cart / Checkout to review.",
      );
    } catch (err) {
      setMessage(err.message || "Unable to save the cart.");
    } finally {
      addingRef.current = false;
      setAdding(false);
    }
  }

  if (detail) {
    return (
      <main className="container">
        <button onClick={() => setDetail(null)}>← Back to results</button>
        <h1>{detail.part_name}</h1>
        {detail.is_discontinued && (
          <p>
            <strong>Discontinued</strong>
          </p>
        )}
        <p>Part number: {detail.part_number}</p>
        <p>
          Category: {detail.category} | Condition: {detail.condition}
        </p>
        {detail.manufacturer && <p>Manufacturer: {detail.manufacturer}</p>}
        <p>Price: ${detail.list_price}</p>
        {detail.description && <p>{detail.description}</p>}
        <h3>Availability by store</h3>
        <table>
          <thead>
            <tr>
              <th>Store</th>
              <th>City</th>
              <th>Stock</th>
            </tr>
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
                  {isEmployee && s.shelf_location
                    ? ` (${s.shelf_location})`
                    : ""}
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

      <form
        onSubmit={search}
        style={{ display: "flex", gap: 8, flexWrap: "wrap" }}
      >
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
          onChange={(e) =>
            setFilters({ ...filters, condition: e.target.value })
          }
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
            <th>Part #</th>
            <th>Name</th>
            <th>Category</th>
            <th>Condition</th>
            <th>Price</th>
            <th>Availability</th>
            <th />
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
                <button onClick={() => showDetail(part.part_id)}>
                  Details
                </button>
                {user?.account_type === "customer" && (
                  <button
                    type="button"
                    disabled={
                      adding ||
                      !storeId ||
                      loadedStoreId !== storeId ||
                      part.is_discontinued ||
                      !part.stocked ||
                      !(part.quantity_on_hand > 0)
                    }
                    onClick={() => addToCart(part)}
                    style={{ marginLeft: 8 }}
                  >
                    {adding ? "Adding…" : "Add to Cart"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
